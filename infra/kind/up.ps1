# Build Roast and run it on a local kind cluster: infra/kind/up.ps1 [-Tag v2]
# Needs Docker Desktop, kind and kubectl. Remove everything with:
#   kind delete cluster --name roast
param([string]$Tag = "v1")

$root = Resolve-Path "$PSScriptRoot/../.."
$ctx = "kind-roast"

function Assert-Ok($step) { if ($LASTEXITCODE -ne 0) { throw "$step failed" } }

if ((kind get clusters) -notcontains "roast") {
    kind create cluster --name roast --wait 180s; Assert-Ok "Creating the cluster"
}

docker build --build-arg LITE=1 -t "roast-backend:$Tag" "$root/backend"; Assert-Ok "Building the image"
kind load docker-image "roast-backend:$Tag" --name roast; Assert-Ok "Loading the image"

# Autoscaling needs CPU metrics, which kind does not ship.
kubectl --context $ctx apply -f https://github.com/kubernetes-sigs/metrics-server/releases/download/v0.8.0/components.yaml
Assert-Ok "Installing metrics-server"
kubectl --context $ctx -n kube-system patch deployment metrics-server --type=json -p '[{\"op\":\"replace\",\"path\":\"/spec/template/spec/containers/0/args\",\"value\":[\"--cert-dir=/tmp\",\"--secure-port=10250\",\"--kubelet-preferred-address-types=InternalIP\",\"--kubelet-use-node-status-port\",\"--metric-resolution=15s\",\"--kubelet-insecure-tls\"]}]'
Assert-Ok "Configuring metrics-server"

# Only the LLM and embedding settings leave backend/.env. The database password
# and login secret are random and belong to this cluster.
kubectl --context $ctx apply -f "$PSScriptRoot/namespace.yaml"; Assert-Ok "Creating the namespace"
$existing = kubectl --context $ctx -n roast get secret roast-backend-secrets --ignore-not-found -o name
if (-not $existing) {
    $password = [guid]::NewGuid().ToString("N")
    $lines = @(Get-Content "$root/backend/.env" | Where-Object { $_ -match '^NVIDIA_[A-Z_]+=' } |
        ForEach-Object { $_ -replace '=(["'']) *(.*)\1$', '=$2' })   # kubectl keeps quotes as part of the value
    $lines += "POSTGRES_PASSWORD=$password"
    $lines += "AUTH_JWT_SECRET=$([guid]::NewGuid().ToString("N"))$([guid]::NewGuid().ToString("N"))"
    $lines += "DATABASE_URL=postgresql://roast:$password@postgres:6543/roast"
    $file = New-TemporaryFile
    try {
        [IO.File]::WriteAllLines($file, $lines)
        kubectl --context $ctx -n roast create secret generic roast-backend-secrets --from-env-file="$file"
        Assert-Ok "Creating the secret"
    } finally { Remove-Item $file }
}

$OutputEncoding = [Text.UTF8Encoding]::new($false)
(kubectl kustomize $PSScriptRoot) -replace 'image: roast-backend:v1$', "image: roast-backend:$Tag" |
    kubectl --context $ctx apply -f -
Assert-Ok "Applying the manifests"
kubectl --context $ctx -n roast rollout status deployment/roast-backend --timeout=300s; Assert-Ok "Rolling out"

Write-Host "Running. To open it, each in its own terminal:"
Write-Host "  kubectl --context $ctx -n roast port-forward svc/roast-backend-svc 8000:80   # http://localhost:8000/docs"
Write-Host "  kubectl --context $ctx -n roast port-forward svc/grafana 3001:3000           # http://localhost:3001"
