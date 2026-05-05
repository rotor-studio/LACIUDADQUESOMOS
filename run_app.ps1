param()

$ErrorActionPreference = "Stop"
$envName = "laciudadquesomos"

conda run -n $envName python -m app.main
