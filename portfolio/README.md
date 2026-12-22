# Clica e Compara

Comparador de preço unitário para supermercado. Informe as ofertas (embalagem, preço, promoção) e descubra qual compensa mais por litro, quilo, unidade ou uso. Um Produto do **Grupo Clix**.

**Demo:** [colocar o link do Cloudflare Pages aqui]

## O que o app faz

- Converte tudo para preço por litro, quilo ou unidade e compara ofertas de embalagens diferentes.
- Considera promoções: leve X pague Y, segunda unidade com desconto, desconto extra e cashback.
- Mede por uso (ex.: preço por lavagem ou por rolo) quando o usuário informa o rendimento.
- Avisa quando a maior embalagem não é a melhor compra.
- Mostra "Até quando compensa": o preço-limite da melhor oferta e a quantidade a partir da qual outra embalagem vence.
- Atalhos com embalagens prontas (água, cerveja, refrigerante, sabão, papel, fralda, café, arroz, leite).
- Histórico local, copia o resultado para WhatsApp, instala como app no celular.

## Decisões de projeto

- **Sem servidor e sem banco:** todo o cálculo roda no navegador, um único HTML. O histórico fica no aparelho (localStorage).
- **Privacidade por padrão:** esta versão não coleta nada.
- **Mobile primeiro:** testado em 360 px, sem rolagem lateral, alvos de toque grandes, foco visível.
- **Regras de cálculo testadas:** empate quando a diferença é menor que 0,5%, grupos de massa, volume e unidade comparados separadamente.

## Versões do projeto

| Branch | Conteúdo |
|---|---|
| `main` | protótipo em JavaScript |
| `versao-python` / `visual-app` | app completo em Python (FastAPI, Jinja2, SQLite, testes pytest), com busca por código de barras |
| `aws-publicacao` | pacote para nuvem: S3, CloudFront, Lambda, DynamoDB e alerta de custo, com template SAM e testes |
| `portfolio-pages` | esta versão, para publicação no Cloudflare Pages |

## Publicar no Cloudflare Pages

1. Cloudflare → Workers & Pages → Create → Pages → Connect to Git → repositório `GrupoClix/clica-e-compara`.
2. Branch: `portfolio-pages`. Build command: vazio. Build output directory: `portfolio/site`.
3. Save and Deploy. O endereço sai no formato `https://nome.pages.dev`.

## Tecnologias

HTML, CSS e JavaScript puros (versão pública); Python, FastAPI, SQLite e pytest (versão servidor); AWS SAM, CloudFront, Lambda e DynamoDB (versão nuvem).
