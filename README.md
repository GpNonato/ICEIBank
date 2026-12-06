# ICEIBank

API REST distribuída desenvolvida em Python com FastAPI. A partir do Sprint 2, as
transferências entre agências são entregues por mensageria (RabbitMQ, padrão
Publish/Subscribe) e os eventos são ordenados com relógio vetorial. No Sprint 3, as
agências passam a eleger uma líder (algoritmo de Bully) e o projeto ganha um app
Flutter offline-first (`app_mobile/`). No Sprint 4, as transferências entre agências
passam a ser transações distribuídas com Two-Phase Commit (2PC) coordenadas pela líder,
o estado vai para o disco, as agências rodam em containers Docker e o resultado de cada
transferência gera um comprovante numa nuvem local (LocalStack).

## Executar com Docker Compose (Sprint 4)

Na raiz do repositório, copie `.env.example` para `.env` e defina o segredo interno
(o `.env` não é versionado):

```text
TOKEN_INTERNO=troque-este-segredo
```

Suba as três agências (portas 4042, 4043 e 4044, as mesmas de antes):

```powershell
docker compose up --build -d
docker compose ps
docker compose logs -f
```

Cada agência grava o estado em um volume (`dados-0`, `dados-1`, `dados-2`, montados em
`/dados`), então `docker compose restart agencia-0` não perde as contas. O
`restart: on-failure` reinicia a agência quando ela cai, e o healthcheck consulta
`GET /saude` a cada 10 segundos.

## Instalar as dependências

Na pasta `agencia`:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Configurar o RabbitMQ (opcional desde o Sprint 4)

Desde o Sprint 4 as transferências não usam mais o RabbitMQ: o broker só carrega os
alertas de saldo baixo e a fila de auditoria. Sem `RABBITMQ_URL`, a agência sobe
normalmente e essas notificações ficam desligadas. Para ligá-las, defina a variável
`RABBITMQ_URL`. Copie
`agencia/.env.example` para `agencia/.env` e informe a AMQP URL da sua instância
CloudAMQP. O arquivo `.env` é carregado automaticamente e fica fora do Git, pois
contém usuário e senha:

```text
RABBITMQ_URL=amqps://usuario:senha@host.cloudamqp.com/vhost
```

Também é possível definir a variável no terminal (`$env:RABBITMQ_URL="..."`) ou usar
um RabbitMQ local (`amqp://localhost`).

Topologia criada pelas agências:

- exchange `iceibank.eventos` do tipo `topic`, durável;
- uma fila durável por agência (`fila-agencia-0`, `fila-agencia-1`, `fila-agencia-2`),
  ligada pela routing key `agencia.<id>.creditar`;
- mensagens publicadas como persistentes.

Para ver quantas mensagens estão retidas em cada fila, sem abrir o painel do CloudAMQP:

```powershell
.\.venv\Scripts\python.exe inspecionar-filas.py
```

## Executar as agências

Também é possível rodar sem Docker. Abra três terminais na pasta `agencia`. Em cada
um, use um ID diferente e o mesmo segredo interno:

```powershell
$env:AGENCIA_ID=0
$env:TOKEN_INTERNO="troque-este-segredo"
.\.venv\Scripts\python.exe -m src.app
```

Use os IDs `0`, `1` e `2`. Com o offset configurado, as agências usam as portas 4042,
4043 e 4044. Fora dos containers, o estado e os logs ficam em `agencia/data/`.

## Transferências com Two-Phase Commit (Sprint 4)

Qualquer agência recebe `POST /transferencias`, mas quem coordena é sempre a líder do
Bully: se a agência não for a líder, ela encaminha o pedido para `/2pc/coordenar` da
líder. As agências da conta de origem (DEBITO) e de destino (CREDITO) são as
participantes:

1. **Votação:** a líder chama `POST /2pc/preparar` nas duas. Quem pode aplicar vota SIM
   e grava a promessa em disco antes de responder; o débito fica **reservado** (o saldo
   não muda, mas o `disponivel` diminui). Sem resposta em 2 segundos conta como NAO.
2. **Decisão:** COMMIT só se as duas votaram SIM. A líder grava a decisão em disco e
   chama `POST /2pc/decidir`; quem não confirmar recebe a decisão de novo a cada 3 segundos.

Respostas ao cliente: 200 com `COMMIT`, 422 com `ABORT` e os `motivos` (ex.: saldo
insuficiente, conta inexistente, agência fora do ar) e 503 se não há líder ou ela não
respondeu. O `idOperacao` enviado pelo cliente torna o pedido idempotente, e
`GET /transferencias/{idOperacao ou txId}` mostra o resultado.

Recuperação: ao subir, a agência aborta as transações que coordenava e que não tinham
decisão gravada (aborto presumido). Um participante que votou SIM e não recebeu a
decisão pergunta à coordenadora em `GET /2pc/status/{txId}` até descobrir.

As rotas do Bully e do 2PC são internas e exigem o cabeçalho `x-token-interno` com o
`TOKEN_INTERNO`. `GET /bully/lider` e `GET /saude` continuam públicas.

### Testes de falha

A variável `FALHA_2PC` derruba a agência num ponto exato do protocolo, uma única vez
(um arquivo marcador no volume evita um loop de quedas). Pontos disponíveis:
`participante-apos-votar`, `participante-antes-de-aplicar`,
`coordenador-antes-de-decidir` e `coordenador-apos-decidir`.

```powershell
docker compose down
$env:FALHA_2PC_2 = "coordenador-antes-de-decidir"
docker compose up -d
# para repetir o cenário:
docker compose exec agencia-2 sh -c "rm -f /dados/falha-*"
# ao terminar:
Remove-Item Env:FALHA_2PC_2
```

### Estado das transações

O script mostra, por agência, as transações 2PC como coordenadora e como participante,
e soma saldos e reservas para conferir que nenhum dinheiro foi criado ou destruído:

```powershell
$env:TOKEN_INTERNO = "troque-este-segredo"
.\.venv\Scripts\python.exe transacoes.py
```

## Nuvem local com LocalStack (Sprint 4)

Depois de gravar a decisão, a líder publica o resultado no tópico SNS
`iceibank-transferencias-concluidas`, fora do caminho crítico (se a nuvem estiver
fora do ar, a transferência conclui do mesmo jeito e o log registra
`NUVEM_PUBLICACAO_FALHOU`). O tópico entrega na fila SQS `comprovantes`, que aciona a
Lambda `gerar-comprovante` (grava o JSON no S3 e um índice no DynamoDB, de forma
idempotente). A Lambda `consultar-comprovante` é exposta pelo API Gateway em
`GET /comprovantes/{txId}`. As duas funções são em Python e ficam em `serverless/`.

1. Crie uma conta no LocalStack e coloque o token no `.env`, junto com o tópico:

   ```text
   LOCALSTACK_AUTH_TOKEN=seu-token
   SNS_TOPIC_ARN=arn:aws:sns:us-east-1:000000000000:iceibank-transferencias-concluidas
   ```

2. Empacote as funções, suba tudo e crie os recursos (a cada vez que o LocalStack subir):

   ```powershell
   .\serverless\empacotar.ps1
   docker compose --profile nuvem up --build -d
   Invoke-RestMethod -Uri "http://localhost:4566/_localstack/health"
   docker compose exec localstack sh /scripts/init.sh
   ```

3. Depois de uma transferência, confira o comprovante:

   ```powershell
   docker compose exec localstack awslocal s3 ls s3://iceibank-comprovantes/comprovantes/
   docker compose exec localstack awslocal dynamodb scan --table-name comprovantes
   Invoke-RestMethod -Uri "http://localhost:4566/restapis/<api-id>/dev/_user_request_/comprovantes/<txId>"
   ```

   O `init.sh` imprime a URL da API com o `<api-id>` no final.

## Funcionalidades adicionais do Sprint 4

- **Endpoint de saúde:** `GET /saude` (público) confirma que a agência grava em disco e
  mostra a líder, as transações em dúvida e os prazos do 2PC; o `docker compose` usa
  essa rota no healthcheck de cada agência.
- **Prazos do 2PC configuráveis:** `TIMEOUT_2PC_MS` (voto e decisão, padrão 2000),
  `INTERVALO_RESOLUCAO_MS` (consulta do participante em dúvida, padrão 3000) e
  `INTERVALO_REENTREGA_MS` (reentrega de decisões, padrão 3000).
- **Dead-letter queue:** a fila `comprovantes` tem uma `RedrivePolicy`: depois de 3
  recebimentos sem sucesso, a mensagem vai para `comprovantes-dlq`, para inspeção.

## Linha do tempo causal

Cada agência grava seus eventos em `agencia/data/eventos-agencia-<id>.jsonl` com o
relógio vetorial (`timestampVetorial`). Para unir os logs e identificar os pares de
eventos concorrentes entre agências diferentes:

```powershell
.\.venv\Scripts\python.exe mesclar-logs.py
```

O script lista os eventos por hora de parede, compara os vetores de todos os pares de
agências diferentes e mostra, para cada transferência entre agências, a relação causal
entre a publicação e o recebimento.

## Eleição de líder (Bully)

Ao subir, cada agência dispara uma eleição: envia `POST /bully/eleicao` para as agências
de ID maior e, se nenhuma responder, vira líder e anuncia o resultado com
`POST /bully/coordenador`. Vence sempre a agência ativa de maior ID. Um heartbeat consulta
a líder a cada 3 segundos (`GET /bully/lider`); se ela não responder dentro de 1 segundo,
a agência registra `LIDER_NAO_RESPONDEU` e inicia uma nova eleição.

```powershell
Invoke-RestMethod -Uri "http://localhost:4042/bully/lider" -Method Get
```

Para reconstruir a linha do tempo de lideranças a partir dos logs das 3 agências:

```powershell
.\.venv\Scripts\python.exe historico-lideranca.py
```

O intervalo do heartbeat e o timeout podem ser alterados pelas variáveis
`BULLY_HEARTBEAT_MS` (padrão 3000) e `BULLY_TIMEOUT_MS` (padrão 1000).

## Sincronização offline-first

`GET /contas/{id}` devolve também o `vetorAtual` da agência. O app guarda esse vetor e,
quando registra uma operação sem conexão, envia depois:

```text
POST /contas/{id}/sincronizar
{"tipo": "DEPOSITO" | "SAQUE" | "TRANSFERENCIA", "valor": 30, "vetorConhecido": [3, 0, 1],
 "idDestino": 4, "idOperacao": "app-..."}
```

Se o vetor conhecido for igual ao vetor atual da agência, a operação é aplicada e a
resposta traz o novo `vetorAtual`. Se a agência avançou desde a leitura do app, ela
responde HTTP 409 com o estado atual da conta e não aplica a operação. O `idOperacao`
evita aplicar duas vezes uma operação reenviada.

## App mobile

O app Flutter fica em `app_mobile/` e usa a mesma API das agências. As instruções de
execução, inclusive no emulador Android, estão em `app_mobile/README.md`.

## Terminal web

Com as agências no ar, abra `http://localhost:4042` no navegador. A pasta `frontend/`
(HTML, CSS e JS puros, sem build) é servida pela própria agência, então não é
preciso subir outro servidor.

Comandos disponíveis (digite `ajuda` para listar):

```text
entrar <usuario> <senha>                    autentica e guarda o token
agencia <0|1|2>                             troca a agência conectada
saldo <conta>                               mostra titular, agência e saldo
depositar <conta> <valor>                   credita um valor na conta
sacar <conta> <valor>                       debita um valor da conta
transferir <origem> <destino> <valor> [id]  transferência atômica (2PC coordenado pela líder)
situacao <id-operacao>                      mostra o resultado (COMMIT/ABORT) da transferência
criar <conta> <nome> <saldo>                abre uma conta na agência conectada
historico <conta>                           lista os eventos da conta
limites                                     mostra os limites e o alerta de saldo
extrato <nome>                              consolida contas nas três agências
status [agencia]                            mostra relógio vetorial e quantidade de contas
swagger [agencia]                           abre a documentação da agência
sair                                        encerra a sessão e remove o token
```

O terminal aceita `Tab` para completar comandos, `↑`/`↓` para navegar no
histórico e mostra o endpoint chamado à direita de cada comando. O token fica em
`localStorage` e a sessão é retomada ao recarregar a página, até expirar.

Como o comando `agencia` chama as outras portas, cada agência libera via CORS as
origens das demais (`localhost` e `127.0.0.1` nas portas 4042-4044).

## Funcionalidades adicionais do Sprint 3

- **Agências ativas no app:** o app consulta as 3 agências a cada 3 segundos e mostra quais
  estão respondendo, quem cada uma considera líder e o tempo de resposta. Avisa quando
  as agências ainda divergem sobre a líder.
- **Histórico de líderes:** `GET /bully/historico` lista as definições de líder vistas por
  uma agência (eleita, anunciada ou queda da líder), exibidas na aba Agências do app.
- **Eleição sob demanda:** `POST /bully/eleicao/forcar` (com token de usuário) dispara uma
  nova eleição na agência; no app, botão "Forçar nova eleição".
- **Timeout configurável:** `BULLY_HEARTBEAT_MS` e `BULLY_TIMEOUT_MS`, exibidos em
  `GET /bully/lider` e na aba Agências do app.

## Funcionalidades adicionais do Sprint 2

### Fila de auditoria

Um consumidor separado assina a exchange com a routing key `#` e recebe uma cópia de
todas as mensagens publicadas por todas as agências. Cada mensagem é gravada em
`agencia/data/auditoria/auditoria-central.jsonl`. A fila `fila-auditoria` é durável:
se o auditor estiver parado, as mensagens ficam retidas até ele voltar.

```powershell
.\.venv\Scripts\python.exe -m src.auditoria
```

### Notificação de saldo baixo

Depois de um saque ou de uma transferência, se o saldo da conta ficar abaixo de
R$ 50,00, a agência publica um alerta na routing key
`agencia.<id>.alerta.saldo-baixo`. Esse tópico é separado do tópico de crédito, então
não chega às filas das agências; a fila de auditoria recebe o alerta e o destaca com
`[ALERTA]`. O limite pode ser alterado pela variável `LIMITE_SALDO_BAIXO` e aparece no
comando `limites` do terminal web.

### Confirmação de entrega

> Substituída no Sprint 4: as transferências entre agências passaram a usar 2PC, e o
> resultado (COMMIT ou ABORT) é conhecido na própria resposta. O texto abaixo descreve
> o comportamento do Sprint 2.

Depois de processar um crédito, a agência de destino publica uma confirmação na routing
key `agencia.<origem>.confirmacao`, com `status` `creditado` ou `falhou` (e o motivo).
A fila da agência de origem também está ligada a essa routing key; ao consumir a
confirmação, a origem atualiza o relógio vetorial e a situação da transferência. A
situação pode ser consultada em `GET /transferencias/{idOperacao}` ou, no terminal web,
com `situacao <id-operacao>`:

- `aguardando confirmação`: o crédito foi publicado e ainda não houve resposta;
- `creditada no destino`: o destino aplicou o crédito;
- `crédito não aplicado no destino`: o destino não conseguiu aplicar o crédito.

### Fila de mensagens não processadas (dead-letter)

> Também do Sprint 2: valia para o crédito assíncrono pelo RabbitMQ.

As filas das agências são declaradas com `x-dead-letter-exchange: iceibank.mortas`.
Quando um crédito falha (por exemplo, conta não encontrada), a mensagem volta para a
fila e é tentada de novo, até 3 vezes, com 1 segundo de intervalo. Na terceira falha,
a agência a rejeita sem requeue e o RabbitMQ a encaminha para `fila-mensagens-mortas`,
que guarda a mensagem original e o cabeçalho `x-death`. A agência de destino registra
`MENSAGEM_ENVIADA_DLQ` e envia à origem uma confirmação com `status: falhou`.

```powershell
.\.venv\Scripts\python.exe inspecionar-filas.py --mortas
```

O RabbitMQ não permite alterar os argumentos de uma fila existente. Se as filas das
agências foram criadas por uma versão anterior, apague-as (vazias) antes de iniciar:

```powershell
.\.venv\Scripts\python.exe inspecionar-filas.py --recriar
```

## Funcionalidades adicionais do Sprint 1

O sistema possui histórico por conta, limite de R$ 1.000,00 por saque e transferência, extrato consolidado entre as três agências, idempotência de transferências e rota de status. Os limites podem ser alterados pelas variáveis `LIMITE_SAQUE` e `LIMITE_TRANSFERENCIA`.

Para demonstrar a idempotência, repita uma transferência com o mesmo identificador:

```text
transferir 0 1 10 demonstracao-1
transferir 0 1 10 demonstracao-1
```

A segunda chamada será reconhecida e não movimentará o saldo novamente.

## Respostas e evidências

As respostas dos roteiros estão em `RESPOSTAS.md`, e as do quiz de recapitulação
do Sprint 2 estão em `RESPOSTAS-FLUXO-EXECUCAO.md`. Os prints de cada sprint ficam em
`evidencias/`.

## Autenticação

O endpoint `POST /auth/login` recebe `usuario` e `senha`. As credenciais locais padrão são:

```text
usuario: gabriel
senha: iceibank123
```

Em outro ambiente, configure `ICEIBANK_USUARIO`, `ICEIBANK_SENHA` e `JWT_SECRET` antes de iniciar as agências. O token expira em 15 minutos por padrão.
