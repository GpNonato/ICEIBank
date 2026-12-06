# Empacota cada função Lambda num .zip com o handler.py na raiz, em serverless/build.
# Uso (na raiz do repositório):  .\serverless\empacotar.ps1
$ErrorActionPreference = "Stop"
$build = Join-Path $PSScriptRoot "build"
New-Item -ItemType Directory -Force -Path $build | Out-Null
foreach ($funcao in "gerar-comprovante", "consultar-comprovante") {
    $origem = Join-Path $PSScriptRoot "$funcao\handler.py"
    $destino = Join-Path $build "$funcao.zip"
    Compress-Archive -Path $origem -DestinationPath $destino -Force
    Write-Host "Gerado $destino"
}
