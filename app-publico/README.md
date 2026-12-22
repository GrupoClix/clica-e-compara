# Clica e Compara: publicação na AWS

Site estático (S3 + CloudFront) e coleta anônima opcional (Lambda + DynamoDB), desenhado para ficar no nível gratuito.

- `site/`: o app (HTML único), aviso de privacidade (rascunho), manifest e ícones
- `backend/coleta/app.py`: função que recebe `POST /api/consulta`
- `backend/tests/`: testes da função (`python3 -m pytest backend/tests`)
- `template.yaml`: infraestrutura (SAM/CloudFormation)
- `deploy.sh`: publica tudo (`EMAIL_ALERTA=voce@email ./deploy.sh`)
- `docs/guia-aws-clica-e-compara.docx`: passo a passo completo

Não foi implantado de verdade ainda (sem credenciais no ambiente de desenvolvimento).
