# Respostas — Sprint 1: ICEIBank

## Parte B — Relógio de Lamport

### 1. Por que usar `max(contador_local, timestamp_recebido) + 1`?

O `max` evita que o relógio volte caso a mensagem tenha um timestamp menor. O `+ 1` registra o recebimento como um novo evento, depois da mensagem recebida.

### 2. Agência no contador 10 recebendo timestamp 3

O novo valor será `11`. Isso mostra que uma agência pode ter um contador maior por processar mais eventos. Esse contador não representa o tempo real.

## Parte D — Transferências

### 1. Por que a transferência local não usa `aoEnviar()` e `aoReceber()`?

Porque as duas contas estão na mesma agência e não existe comunicação entre processos. Na transferência entre agências, uma mensagem é enviada e recebida, por isso essas operações são necessárias.

### 2. O saldo foi revertido depois da falha?

Não. O saldo caiu de 20 para 10 mesmo com a falha. Isso deixa o sistema inconsistente, porque o valor saiu da origem e não chegou ao destino.

### 3. Duas formas de corrigir o problema no Sprint 4

Uma opção é usar 2PC, confirmando a operação nas duas agências antes de concluí-la. Outra opção é usar Saga, fazendo uma operação de compensação para devolver o valor quando o crédito falhar.

## Parte E — Linha do tempo unificada

### Observação da linha do tempo

As três agências registraram `CRIAR_CONTA` com timestamp Lamport 1. Esses eventos são concorrentes, pois aconteceram de forma independente. Também houve dois eventos com timestamp 2, e a ordem mostrada não foi a mesma da hora de parede.

### 1. Timestamps diferentes garantem relação causal?

Não. Se um evento causou outro, seu timestamp será menor. Mas apenas ver timestamps diferentes não prova que um evento influenciou o outro.

### 2. O relógio de Lamport distingue concorrência com certeza?

Não. Ele ordena os eventos, mas não identifica sozinho se eles são concorrentes. O relógio vetorial resolve essa limitação ao guardar o progresso de cada processo.

## Parte F — Autenticação JWT

### Decisões de implementação

O login usa usuário e senha, pois é uma forma simples de autenticação para este sprint, que ainda não possui banco de dados de usuários. As credenciais podem ser alteradas por variáveis de ambiente. O token expira em 15 minutos.

As chamadas entre agências usam um JWT próprio com o tipo `agencia`. Assim, o crédito remoto continua protegido sem usar o token da pessoa que iniciou a transferência.

### 1. Diferença entre autenticação e autorização

Autenticação confirma quem está acessando. Autorização define o que essa pessoa pode fazer. O sistema distingue tokens de usuário e de agência, mas ainda não verifica o dono da conta. Portanto, um usuário autenticado consegue operar qualquer conta.

### 2. Por que o JWT não exige consulta ao banco de dados?

Porque o servidor verifica a assinatura usando a chave secreta. Isso facilita a escalabilidade, pois diferentes instâncias podem validar o token sem compartilhar sessões em memória.

### 3. O que acontece se a chave secreta vazar?

Quem possuir a chave poderá criar tokens válidos e se passar por usuários ou agências. Nesse caso, a chave precisa ser trocada e os tokens antigos devem deixar de ser aceitos.

## Parte G — Frontend

### Decisões de implementação

O frontend foi desenvolvido com HTML, CSS e JavaScript puro, sem framework e sem processo de build. A interface segue o estilo de um terminal bancário e é servida pela própria API. O comando `agencia` permite selecionar qualquer uma das três agências.

### 1. Como o frontend reenvia o token?

Depois do login, o token é salvo no `localStorage`. Antes de cada chamada protegida, o JavaScript adiciona o cabeçalho `Authorization: Bearer <token>`.

### 2. O que acontece quando o token expira?

Quando a API retorna HTTP 401, a interface mostra a mensagem de erro, remove o token salvo e encerra a sessão. A pessoa precisa executar o login novamente.

### 3. Onde estão Model, View e Controller?

O Model está nas funções que fazem as chamadas à API e guardam o estado. A View está no `index.html`, no `styles.css` e na saída exibida no terminal. O Controller está no `app.js`, que interpreta os comandos e coordena a interface com a API. Como o projeto é pequeno, Model e Controller ficam no mesmo arquivo JavaScript.

## Funcionalidade adicional escolhida — Seção 2.1

A funcionalidade escolhida foi a idempotência de transferências. Ela foi escolhida porque uma requisição pode ser reenviada por falha de rede ou repetição da pessoa usuária. Sem idempotência, o mesmo débito poderia ser aplicado duas vezes. Cada transferência recebe um identificador único e, quando ele é repetido, o sistema retorna o resultado anterior sem movimentar novamente os saldos.

Além da funcionalidade escolhida, foram implementados outros recursos complementares.

### Histórico de transações por conta

O endpoint `GET /contas/{id}/historico` filtra o registro de eventos e mostra apenas as operações relacionadas à conta informada. No frontend, ele é acessado com `historico <conta>`.

### Limite por operação

Saques e transferências possuem limite padrão de R$ 1.000,00 por operação. A regra reduz o risco de uma movimentação muito alta e pode ser configurada por variável de ambiente. O comando `limites` mostra os valores atuais.

### Extrato consolidado

O endpoint `GET /extratos/consolidado/{nome}` consulta as três agências usando autenticação interna e soma os saldos das contas que possuem o mesmo titular. No frontend, ele é acessado com `extrato <nome>`.

### Idempotência de transferências

Cada transferência possui um identificador de operação. Se a mesma requisição for repetida com o mesmo identificador, o sistema retorna o resultado anterior sem aplicar outro débito ou crédito.

### Status da agência

O endpoint `GET /status` informa se a agência está disponível, o valor atual do relógio de Lamport e a quantidade de contas em memória. O frontend permite consultar com `status <agencia>`.

### Acesso ao Swagger

O comando `swagger <agencia>` abre a documentação da agência escolhida em uma nova aba do navegador.

## Declaração de uso de IA

Foi utilizada IA para a criação do frontend e revisão das respostas.


# Respostas — Sprint 2: ICEIBank

## Parte B — Relógio vetorial

### Decisões de implementação

O relógio vetorial guarda uma posição para cada agência e segue as três regras do roteiro. O registro de eventos passou a gravar o vetor completo no lugar do valor de Lamport.

### 1. O que acontece com o tamanho do vetor com 10 agências?

Cada mensagem passaria a levar 10 números, pois o vetor tem uma posição por agência. Com 10 agências isso não é um problema. Em sistemas com milhares de processos, o vetor fica grande e todos precisam conhecer a quantidade de participantes.

### 2. V1 = [3, 1, 0] e V2 = [3, 2, 0]

V1 aconteceu antes de V2. Todas as posições de V1 são menores ou iguais às de V2, e a segunda posição é menor.

### 3. V1 = [3, 1, 0] e V2 = [1, 3, 0]

Os eventos são concorrentes. V1 é maior na primeira posição e V2 é maior na segunda, então nenhum dos dois vem antes do outro.

## Parte C — Publish/Subscribe entre agências

### Decisões de implementação

A integração usa a biblioteca aio-pika, que é assíncrona e funciona junto com o FastAPI sem precisar de outra thread. A URL do RabbitMQ fica em um arquivo .env, que não vai para o Git porque contém usuário e senha. A rota de crédito remoto do Sprint 1 foi removida.

### 1. O que aconteceu quando a Agência 1 voltou?

Enquanto a Agência 1 estava fora do ar, a mensagem ficou retida na fila. Quando ela voltou, a mensagem foi entregue, mas o log registrou CREDITO_REMOTO_FALHOU porque a conta não existia mais. A mensageria funcionou. O problema é que as contas ficam em memória e foram perdidas no reinício.

### 2. O que melhorou e o que continua em aberto?

A mensagem não se perde mais quando a agência de destino está fora do ar, e a origem não precisa esperar o destino responder. Porém, o débito foi aplicado na origem e o crédito não chegou ao destino. O sistema continua inconsistente, e essa correção fica para o Sprint 4.

### 3. O consumidor sem JWT é um problema de segurança?

Sim. Quem tiver a URL do RabbitMQ consegue publicar uma mensagem de crédito sem passar pela API. Hoje as três agências usam o mesmo usuário, então seria melhor ter um usuário por agência e assinar as mensagens.

## Parte D — Linha do tempo causal

### 1. O que torna confiável a comparação com o relógio vetorial?

O vetor mostra quantos eventos de cada agência eram conhecidos no momento do evento. Comparando posição por posição, dá para saber se um evento veio antes do outro ou se eles são concorrentes. O relógio de Lamport usa só um número e perde essa informação.

### 2. Par concorrente encontrado no teste

O script mostrou como concorrentes a criação da conta na Agência 0, com vetor [1, 0, 0], e a criação da conta na Agência 2, com vetor [0, 0, 1]. Faz sentido, porque as duas agências não trocaram mensagens e uma não sabia do evento da outra. A transferência entre agências não apareceu como concorrente, pois o envio veio antes do crédito.

### 3. O algoritmo O(n²) seria um problema com milhões de eventos?

Sim, porque o número de comparações cresce muito rápido. Uma solução é comparar apenas eventos relacionados, como os da mesma conta ou da mesma operação.

## Funcionalidade adicional escolhida — Seção 2.1

A funcionalidade escolhida foi a fila de mensagens não processadas (dead-letter queue). Ela foi escolhida porque, no teste de resiliência, o crédito para uma conta inexistente era descartado. Agora a mensagem é tentada três vezes e, se continuar falhando, vai para uma fila separada. Assim, ela pode ser analisada depois.

Além da funcionalidade escolhida, foram implementados outros recursos complementares.

### Fila de auditoria

Um consumidor separado recebe uma cópia de todas as mensagens publicadas pelas agências e grava tudo em um log central.

### Notificação de saldo baixo

Quando um saque ou uma transferência deixa a conta com menos de R$ 50,00, a agência publica um alerta em um tópico separado. O limite pode ser alterado por variável de ambiente.

### Confirmação de entrega

Depois de processar o crédito, a agência de destino envia uma confirmação para a agência de origem. A origem passa a saber se o crédito foi aplicado ou se falhou. O comando situacao do frontend mostra essa informação.

## Declaração de uso de IA

Foi utilizada IA para apoiar a implementação do Sprint 2, a captura das evidências e a revisão das respostas.


# Respostas — Sprint 3: ICEIBank

## Parte A — Mensagens de eleição e coordenador

### Decisões de implementação

O algoritmo foi adaptado para Python com httpx e tarefas do asyncio, com timeout de 1 segundo nas chamadas entre agências. A eleição começa logo depois que a agência passa a aceitar conexões.

### 1. Por que o Bully elege o maior ID?

É só uma regra combinada, que garante um único vencedor. Se fosse invertida, a Agência 0 seria a líder, e o resultado continuaria correto, desde que todas usassem a mesma regra.

### 2. Mais de uma agência declarou TORNOU_LIDER. É um bug?

Não. As agências subiram em momentos diferentes: a 0 virou líder sozinha, depois a 1 e por fim a 2, que anunciou o resultado para as outras. Cada uma decidiu com o que via no momento, e todas convergiram para a Agência 2.

### 3. A falta de autenticação em /bully/eleicao é um problema?

Sim. Qualquer um poderia disparar eleições em sequência ou, pela rota de coordenador, anunciar uma líder falsa. Como no Sprint 4 a líder vai coordenar transações, essas rotas deveriam exigir o token de agência.

## Parte B — Heartbeat e failover automático

### 1. Heartbeat de 100 ms ou de 60 segundos

Com 100 ms a queda é percebida rápido, mas a rede fica cheia de consultas e qualquer lentidão vira uma eleição. Com 60 segundos, o sistema pode ficar até um minuto sem líder. No teste, com 3 segundos, a nova líder foi eleita em cerca de 5 segundos.

### 2. A agência que volta retoma a liderança. Isso é desejável?

Nem sempre, pois provoca uma nova troca mesmo com a líder atual funcionando. Se isso acontecer no meio de uma transação coordenada pela líder, os participantes podem ficar sem saber se confirmam ou desfazem.

### 3. E se a rede estiver lenta e passar de 1 segundo?

Uma agência viva seria tratada como fora do ar. Isso causaria eleições desnecessárias e até duas agências se declarando líderes ao mesmo tempo.

## Parte C — Observando a eleição

### 1. Quantas vezes a liderança mudou na subida?

Duas vezes: da Agência 0 para a 1 e da 1 para a 2, em cerca de 4 segundos. O resultado final não muda, mas há custo de mensagens extras, esperas de timeout e um período em que as agências não concordam sobre a líder.

## Parte D — App Flutter

### Decisões de implementação

O app usa o pacote http, guarda o token JWT no aparelho e envia cada operação para a agência número da conta % 3. A líder aparece no topo da tela inicial e é consultada a cada 3 segundos.

### 1. Com que frequência o app consulta /bully/lider?

A cada 3 segundos, o mesmo intervalo do heartbeat. Consultar mais rápido não ajudaria muito, porque a eleição leva alguns segundos, e gastaria mais bateria e dados.

### 2. E se duas agências responderem líderes diferentes?

O app mostra o que a agência consultada respondeu, e a diferença some na consulta seguinte. Como a líder ainda é só informativa, isso não é um problema real.

### 3. O que foi reaproveitado do frontend web?

Foram reaproveitados os endpoints, o envio do token, a saída no 401 e as mensagens de erro da API. No mobile, foi preciso tratar a perda de conexão, guardar os dados no aparelho e pausar as consultas em segundo plano.

## Parte E — Sincronização offline-first no backend

### Decisões de implementação

A consulta de saldo passou a devolver o vetorAtual, e a sincronização aceita depósito, saque e transferência. No teste, a sincronização com o vetor [9, 5, 3] recebeu 409 e foi aplicada ao usar o vetor [10, 5, 3] devolvido no conflito.

### 1. Por que comparar o vetor, e não só o saldo?

O vetor mostra que algo aconteceu na agência mesmo que o saldo volte ao mesmo valor, como um depósito seguido de um saque igual. Comparar só o saldo aceitaria uma operação feita com informação antiga.

### 2. Por que qualquer mudança no vetor vira conflito?

Porque o vetor é da agência inteira e muda com operações de qualquer conta. Para detectar por conta, cada conta precisaria ter sua própria versão.

### 3. O que o app deve fazer com o 409?

Mostrar o saldo real e perguntar à pessoa, já que se trata de dinheiro. O app só reenvia sozinho quando o saldo real é igual ao esperado, pois nesse caso a conta não mudou.

## Parte F — App Flutter offline-first

### Decisões de implementação

O app guarda as contas e as operações no SQLite. Sem conexão, a operação vai para uma fila e é enviada sozinha quando a rede volta.

### 1. Qual biblioteca de armazenamento local foi escolhida?

Foi escolhido o sqflite, porque as contas e a fila de operações se encaixam bem em tabelas. O Hive e o Drift também foram considerados, mas o Hive só guarda chave e valor e o Drift exige geração de código.

### 2. O que aconteceu na tela quando a sincronização foi recusada?

O app mostrou um aviso com o saldo esperado e o saldo real, com as opções Depois, Descartar e Reenviar. A operação ficou marcada como Conflito, para a pessoa decidir o que fazer.

### 3. Que risco a UI otimista traz para um app bancário?

A pessoa pode tomar decisões com um saldo que ainda não foi confirmado. Por isso o saldo provisório aparece em destaque, junto com o saldo confirmado, e as operações pendentes ficam marcadas.

## Funcionalidade adicional escolhida — Seção 2.1

A funcionalidade escolhida foi o indicador de agências ativas no app. Ela foi escolhida porque o painel só mostrava a líder, sem indicar quais agências estavam fora do ar. O app passou a consultar as três agências e mostra quais estão ativas e quem cada uma considera líder. No teste, ao derrubar a Agência 2, o app mostrou "Agências ativas (2 de 3)".

Além da funcionalidade escolhida, foram implementados outros recursos complementares.

### Histórico de líderes

O endpoint GET /bully/historico lista as últimas trocas de líder vistas pela agência, e o app mostra esse histórico na aba Agências.

### Eleição sob demanda

O endpoint POST /bully/eleicao/forcar dispara uma nova eleição. No app, isso é feito pelo botão Forçar nova eleição.

### Timeout configurável

O intervalo do heartbeat e o timeout podem ser alterados pelas variáveis BULLY_HEARTBEAT_MS e BULLY_TIMEOUT_MS.

## Declaração de uso de IA

Foi utilizada IA para apoiar a implementação do Sprint 3, a captura das evidências e a revisão das respostas.

# Respostas — Sprint 4: ICEIBank

## Parte A — Persistência, containers e rotas internas protegidas

### Decisões de implementação

O estado de cada agência fica em um único arquivo JSON no volume `/dados`, gravado num temporário e depois renomeado. As rotas internas do Bully e do 2PC exigem o cabeçalho `x-token-interno`, e as agências mantêm as portas 4042 a 4044 no Docker.

No teste, as três agências subiram `healthy` e elegeram a Agência 2. A chamada sem token recebeu 401 e, depois de reiniciar a Agência 0, a conta continuou com saldo 1050.

### 1. Por que gravar num temporário e depois renomear?

Porque a troca de nome é atômica: o arquivo fica com a versão antiga inteira ou com a nova inteira. Escrevendo por cima, uma queda no meio deixaria um JSON cortado, e a agência não conseguiria carregar o estado ao voltar.

### 2. E se o volume fosse removido?

O container voltaria com o disco vazio e todas as contas sumiriam. No meio de um 2PC, um participante esqueceria que votou SIM e que reservou o dinheiro, e um lado poderia aplicar a transferência enquanto o outro não.

### 3. O relógio vetorial reiniciado pode violar a causalidade?

Pode. Se a agência estava em [8, 2, 5] e volta a [0, 0, 0], seus próximos eventos parecem anteriores aos que ela já tinha registrado. Nos testes, a Agência 1 voltou de uma queda registrando eventos com vetor [0, 3, 0]. A correção é gravar o vetor junto com o estado e recarregá-lo ao subir.

### 4. Quais são os limites do token compartilhado?

É um único segredo para todas as agências, então quem o descobrir pode chamar qualquer rota interna, inclusive mandar um COMMIT falso. Ele também trafega sem criptografia. Seria melhor usar TLS mútuo, com um certificado por agência, e deixar as rotas internas numa rede privada.

## Parte B — O participante do 2PC

### Decisões de implementação

A checagem do saldo disponível e a reserva acontecem sem intercalar com outra requisição, porque rodam no event loop sem pausas no meio. A falha injetada derruba o processo na hora com `os._exit(1)`.

No teste, o voto SIM reservou R$ 100, o COMMIT enviado duas vezes debitou uma vez só, e o ABORT liberou a reserva sem mudar o saldo.

### 1. Por que gravar a promessa antes de responder SIM?

Porque o SIM é um compromisso. Se a agência respondesse e caísse antes de gravar, voltaria sem lembrar da transação, e o coordenador poderia decidir COMMIT com o débito nunca aplicado.

### 2. O que significa ser idempotente aqui?

Receber a mesma mensagem mais de uma vez tem o mesmo efeito de recebê-la uma vez. Isso é obrigatório porque o coordenador reenvia quando a resposta se perde, e sem idempotência cada reenvio debitaria de novo.

### 3. Por que o participante não pode abortar sozinho depois do SIM?

Porque o coordenador pode já ter decidido COMMIT e o outro participante pode já ter aplicado o crédito. Depois do SIM, a decisão deixa de ser dele.

### 4. Por que reservar em vez de debitar na fase 1?

Porque a transação ainda pode ser abortada. Sem reserva, duas transferências de R$ 800 de uma conta com R$ 1000 receberiam SIM e a conta ficaria negativa. Com a reserva, a segunda vê só R$ 200 disponíveis e vota NAO.

## Parte C — O coordenador, a recuperação e a nova transferir

### Decisões de implementação

O coordenador pede os votos em paralelo com timeout de 2 segundos, grava a decisão e depois a envia. Decisões não confirmadas são reenviadas a cada 3 segundos, e o `idOperacao` do app continua evitando transferências repetidas.

No teste no Docker, a transferência de R$ 100 pedida à Agência 0 foi coordenada pela Agência 2 e concluiu com COMMIT. Transferências com saldo insuficiente e para a conta 99 voltaram 422 com ABORT, sem mudar os saldos.

### 1. Por que gravar a decisão antes de comunicá-la?

Porque, depois que um participante recebe a decisão, ela não pode mudar. Se o coordenador enviasse COMMIT e caísse antes de gravar, ao voltar ele responderia ABORT pelo aborto presumido, e cada participante faria uma coisa.

### 2. Por que o aborto presumido é seguro, mas presumir COMMIT não seria?

Sem decisão gravada, nenhum participante recebeu COMMIT, então abortar só libera reservas. Presumir COMMIT seria errado porque algum participante pode ter votado NAO ou nem ter reservado o valor.

### 3. A mesma agência pode ser coordenadora e participante?

Pode. Cada papel guarda o seu próprio registro, e o coordenador fala com o participante pelas mesmas rotas, mesmo sendo a própria agência. Foi o caso da transferência da conta 2 para a conta 0.

### 4. O que o 2PC garante que o Sprint 2 não garantia?

No Sprint 2 o débito era aplicado antes de o crédito ser entregue, e uma falha fazia o dinheiro sumir. Com o 2PC, ou as duas operações acontecem ou nenhuma acontece. O custo é mais latência e menos disponibilidade, porque a transferência depende de todas as agências envolvidas estarem no ar.

## Parte D — Testes de falha

Os cenários rodaram no Docker Compose com reinício automático. A falha foi ativada recriando só a agência alvo com a variável `FALHA_2PC`. As contas tinham saldos 950, 600 e 300, somando R$ 1850, e a líder era a Agência 2.

### Cenário 1: participante fora do ar na fase 1

- **O que foi feito:** a Agência 1 foi parada e foi pedida uma transferência da conta 0 para a 1.
- **Esperado:** ABORT por timeout, sem débito.
- **Observado:** 422 com "Agência 1 não respondeu a tempo". Quando a agência voltou, a líder registrou `2PC_DECISAO_ENVIADA {'para': 1, 'decisao': 'ABORT'}` e `2PC_CONCLUIDA`.
- **Invariante:** soma 1850, nenhuma reserva.

### Cenário 2: participante cai depois de votar

- **O que foi feito:** a Agência 1 caiu logo depois de votar SIM em uma transferência da conta 1 para a 2.
- **Esperado:** o coordenador decide ABORT, e a agência descobre isso ao voltar.
- **Observado:** a líder registrou `2PC_VOTO_TIMEOUT` e `2PC_DECISAO_ABORT`. O Docker reiniciou a Agência 1, que registrou `2PC_RESOLVIDA_POR_CONSULTA` com ABORT.
- **Invariante:** soma 1850, conta 1 sem reserva.

### Cenário 3: coordenador cai antes de decidir

- **O que foi feito:** a líder caiu depois de receber os dois votos SIM.
- **Esperado:** os participantes ficam em dúvida e liberam as reservas quando a líder volta.
- **Observado:** o cliente recebeu 503 e as Agências 0 e 1 registraram `2PC_BLOQUEADA_AGUARDANDO_COORDENADOR`. A líder voltou, registrou `2PC_ABORTO_PRESUMIDO`, e as reservas foram liberadas.
- **Invariante:** soma 1850, nenhuma reserva.

### Cenário 4: coordenador cai depois de decidir COMMIT

- **O que foi feito:** a líder caiu logo depois de gravar COMMIT.
- **Esperado:** ao voltar, ela entrega o COMMIT e a transferência se completa.
- **Observado:** a líder registrou `2PC_DECISAO_COMMIT`, caiu, e o cliente recebeu 503. Depois do reinício, ela registrou `2PC_CONCLUIDA {'decisao': 'COMMIT'}`, e a conta 0 foi para 850 e a conta 1 para 700.
- **Invariante:** soma 1850. A transferência aconteceu, mas o cliente viu um erro.

### Cenário 5: o bloqueio do 2PC

- **O que foi feito:** repetição do cenário 3 com o reinício automático da Agência 2 desligado, para ela continuar fora do ar.
- **Esperado:** os participantes ficam bloqueados até o coordenador voltar.
- **Observado:** as Agências 0 e 1 registraram `2PC_BLOQUEADA_AGUARDANDO_COORDENADOR`, a conta 0 ficou com R$ 100 reservados e um saque de R$ 900 recebeu 422. A Agência 1 registrou `TORNOU_LIDER`, mas não resolveu nada. Quando a Agência 2 voltou, registrou `2PC_ABORTO_PRESUMIDO` e a reserva foi liberada.
- **Invariante:** soma 1850 ao final. A reserva ficou presa só enquanto o coordenador esteve fora.

### 1. No cenário 2, por que não há inconsistência?

Porque o voto SIM é só uma promessa, e nada foi aplicado. O coordenador decidiu ABORT, e o participante descobriu isso ao voltar, antes de liberar a reserva.

### 2. O cenário 5 é falha de segurança ou de disponibilidade?

De disponibilidade. O dinheiro não foi criado nem perdido, e os dois lados ficaram iguais. O que falha é o progresso: a transação não termina e o valor reservado fica preso.

### 3. O cliente recebeu erro, mas a transferência aconteceu. Isso é aceitável?

Só se o cliente tiver como descobrir o resultado real, senão ele tenta de novo e transfere duas vezes. Por isso existe a consulta `GET /transferencias/{id}` e o comprovante da Parte F, e repetir o pedido com o mesmo `idOperacao` devolve o resultado já decidido.

### 4. Quem resolve as transações da líder antiga?

O código não cobre esse caso: só a líder antiga resolve, porque os participantes continuam perguntando à agência que coordenou. A nova líder não conhece essas transações. Para resolver isso, seria preciso replicar as decisões entre as agências, como fazem o Paxos e o Raft.

## Parte E — Observabilidade das transações

### Decisões de implementação

O script foi feito em Python, como os outros da pasta, e também mostra a soma dos saldos e dos valores reservados. Depois de uma transferência bem-sucedida, a Agência 2 mostrou a coordenação em `CONCLUIDA` com COMMIT, e as agências das duas contas mostraram o débito e o crédito em `COMMITADO`. Durante o bloqueio, ele mostrou as participações em `PREPARADO` nas Agências 0 e 1, R$ 100 reservados e a Agência 2 fora do ar.

### 1. O estado só cresce. Isso é um problema?

Sim, porque o arquivo é reescrito inteiro a cada mudança e fica cada vez mais lento. Uma solução é apagar as transações concluídas depois de um prazo, mas só depois de todos os participantes confirmarem, senão o coordenador responderia ABORT a uma transação que terminou em COMMIT.

### 2. Quando o vetor ajuda mais que o horário de parede?

Quando é preciso saber se um evento de uma agência foi causado por outro de outra agência, como um COMMIT aplicado depois da decisão da líder. Os relógios das máquinas podem estar dessincronizados, e o vetor mostra a relação de causa com certeza.

## Parte F — Nuvem local com LocalStack

### Decisões de implementação

A coordenadora publica o resultado no SNS em segundo plano, sem atrasar o 2PC. As duas Lambdas foram escritas em Python, e cada pacote leva só o `handler.py`.

No teste no LocalStack, as transferências com COMMIT e com ABORT geraram o comprovante no S3 e no DynamoDB, e a API devolveu esse comprovante pelo `txId`. Com o LocalStack parado, a transferência concluiu normalmente e o log registrou `NUVEM_PUBLICACAO_FALHOU`. Quando o LocalStack voltou, o comprovante dela não existia, porque a publicação não é repetida e o LocalStack volta vazio. Os cenários 2 e 3 da Parte D repetidos com o SNS ativo tiveram o mesmo resultado de antes.

### 1. Onde a gerar-comprovante é idempotente?

No `put_item` com `ConditionExpression="attribute_not_exists(txId)"`, que ignora a segunda gravação do mesmo `txId`, e no S3, que usa o `txId` como nome do arquivo. Isso importa quando a Lambda grava o comprovante, mas cai antes de confirmar a mensagem. No teste, publicar o mesmo evento de novo não criou outro item.

### 2. Por que batchItemFailures em vez de lançar exceção?

Uma exceção faz o lote inteiro voltar para a fila, e as mensagens que já deram certo seriam processadas de novo. Com `batchItemFailures`, só a mensagem que falhou volta.

### 3. E se a coordenadora cair entre decidir e publicar?

O comprovante nunca é gerado, o que é um problema quando ele é a forma de o cliente saber o resultado. Com o padrão outbox, o evento seria gravado junto com a decisão e publicado depois, mesmo que a agência caísse no meio.

### 4. Containers para a coordenação, serverless para o comprovante

A coordenação precisa de estado em disco, de tarefas sempre rodando e de endereço fixo, o que combina com containers, que custam mesmo parados e escalam manualmente. O comprovante é uma tarefa curta e disparada por evento, que combina com serverless: escala sozinho e só custa quando roda, mas a primeira execução demora. O 2PC numa Lambda seria uma má ideia, porque ela não guarda estado e pode ser encerrada a qualquer momento.

### 5. Onde a AWS real pode se comportar diferente?

Principalmente nas permissões, porque o LocalStack aceita qualquer papel e a AWS exige políticas IAM para cada acesso. Também mudam os limites, a latência e o custo de cada serviço.

## Funcionalidade adicional escolhida — Seção 2.1

A funcionalidade escolhida foi o endpoint de saúde. Ela foi escolhida porque, com as agências em containers, o Docker só sabia se o processo existia, não se a agência estava respondendo. O `GET /saude` mostra a líder, as transações em dúvida e os prazos do 2PC, e é usado no healthcheck do Docker Compose. No teste, as três agências apareceram como `healthy`.

Além da funcionalidade escolhida, foram implementados outros recursos complementares.

### Prazos do 2PC configuráveis

O timeout dos votos e os intervalos de resolução e de reentrega podem ser alterados por variáveis de ambiente.

### Dead-letter queue na fila de comprovantes

Uma mensagem que a Lambda não consegue processar é tentada três vezes e depois vai para a fila `comprovantes-dlq`. No teste, uma mensagem inválida chegou à DLQ depois das três tentativas.

### Terminal web com o resultado do 2PC

O comando `transferir` mostra se a transferência terminou com COMMIT, e o `situacao` mostra se ela foi efetivada ou abortada.

## Declaração de uso de IA

Foi utilizada IA para apoiar a implementação do Sprint 4, a captura das evidências e a revisão das respostas.
