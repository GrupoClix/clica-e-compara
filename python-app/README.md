# Clica e Compara em Python

Versão completa do app em Python, feita para estudar: tem a conta, o site (interface), o banco de dados e a busca por código de barras. As regras são as mesmas do app em JavaScript.

## Como rodar

Precisa do Python 3.10 ou mais novo.

```bash
cd python-app
python3 -m venv .venv
source .venv/bin/activate          # no Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Abre **http://127.0.0.1:8000**. Para ver o exemplo do sabão, toca em "Vê um exemplo".

Testes (44 no total):

```bash
pytest tests/ -v
```

## Onde fica cada coisa

```
python-app/
├── app/
│   ├── formatacao.py   dinheiro, números e leitura do que a pessoa digita
│   ├── calculo.py      A CONTA: promoção, preço por kg/litro/uso, ranking, empate, flagra
│   ├── textos.py       transforma o cálculo em frases e em dados para a tela
│   ├── formulario.py   converte o texto do formulário em objetos Oferta
│   ├── produtos.py     código de barras: valida, lê "3 L", busca (banco -> Open Food Facts -> Cosmos)
│   ├── banco.py        SQLite: produtos, consultas e histórico de preços; exporta CSV
│   ├── main.py         as rotas do site e da API em JSON
│   ├── templates/      as páginas (Jinja2): só desenham, não fazem conta
│   └── static/         style.css (marca) e app.js (copiar e câmera, opcional)
└── tests/              testes do cálculo, da busca e do site inteiro
```

## Ordem de leitura sugerida

1. `calculo.py`: o coração. Não depende de web nem de banco.
2. `textos.py` e `formulario.py`: como número vira frase e texto vira número.
3. `main.py`: o que acontece em cada botão.
4. `templates/index.html` e `_resultado.html`: como o Python vira tela.
5. `banco.py` e `produtos.py`: dados e código de barras.
6. `tests/`: os testes mostram exemplos de uso de cada parte.

## O caminho de um clique

1. O navegador manda o formulário (`POST /`) com o botão apertado em `acao` (`comparar`, `add`, `del:1`, `buscar:0`, `salvar`).
2. `main.tratar_formulario` lê os campos (`formulario.ler_campos`) e executa a ação.
3. `pagina()` converte o texto em `Oferta`, chama `calcular` e `comparar`, e monta os dados da tela com `textos.visao_grupos`.
4. O template `index.html` desenha tudo e a página volta pronta. Sem JavaScript no meio: o site funciona mesmo com o JavaScript desligado.

## Código de barras

- Digita o código e toca em **Busca**. A ordem é: seu banco, Open Food Facts, Cosmos (só com `COSMOS_TOKEN`).
- Quando ninguém conhece o produto, preenche na mão e salva a consulta: na próxima leitura o app lembra.
- O botão **Câmera** aparece em celulares e navegadores com câmera. Só funciona em `https` ou `localhost`.

Ainda **não testados** de verdade: a leitura pela câmera (precisa de um celular e de endereço https) e a consulta ao Cosmos (precisa de token). O resto está coberto por testes.

## API em JSON

- `GET /api/produto/{codigo}`: busca o produto.
- `POST /api/comparar`: faz a comparação sem tela. Veja `ComparacaoEntrada` em `main.py`. A documentação interativa fica em `/docs`.

## Limites desta versão

- Banco SQLite em arquivo (`dados/clica.db`): ótimo para testar, não serve para várias instâncias na nuvem.
- Não há login nem proteção: não publique na internet como está. O histórico e o cadastro ficariam abertos a qualquer pessoa.
- Para subir na AWS: trocar `banco.py` por DynamoDB ou PostgreSQL (as funções públicas continuam as mesmas) e rodar o FastAPI numa função Lambda com o adaptador Mangum, ou num container.
