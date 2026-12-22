#!/usr/bin/env bash
# Publica o Clica e Compara na AWS. Uso: ./deploy.sh [nome-da-stack] [regiao]
set -euo pipefail
STACK="${1:-clica-e-compara}"
REGIAO="${2:-sa-east-1}"
cd "$(dirname "$0")"

if [ ! -f .segredo ]; then
  python3 -c "import secrets;print(secrets.token_urlsafe(32))" > .segredo
  chmod 600 .segredo
fi

sam build
sam deploy --stack-name "$STACK" --region "$REGIAO" \
  --capabilities CAPABILITY_IAM --resolve-s3 \
  --parameter-overrides "OrigemSegredo=$(cat .segredo)" \
  "EmailAlerta=${EMAIL_ALERTA:?Defina EMAIL_ALERTA=seu@email}" \
  "Dominio=${DOMINIO:-}" "CertificadoArn=${CERTIFICADO_ARN:-}"

saida() { aws cloudformation describe-stacks --stack-name "$STACK" --region "$REGIAO" \
  --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text; }
BUCKET="$(saida Bucket)"; DIST="$(saida DistribuicaoId)"

aws s3 sync site/ "s3://$BUCKET" --delete --region "$REGIAO" \
  --cache-control "public,max-age=300" --exclude "fonts/*" --exclude "*.png"
aws s3 sync site/fonts "s3://$BUCKET/fonts" --region "$REGIAO" --cache-control "public,max-age=31536000,immutable"
aws s3 sync site/ "s3://$BUCKET" --region "$REGIAO" --exclude "*" --include "*.png" --cache-control "public,max-age=86400"
aws cloudfront create-invalidation --distribution-id "$DIST" --paths "/*" >/dev/null
echo "Pronto: $(saida EnderecoCloudFront)"
