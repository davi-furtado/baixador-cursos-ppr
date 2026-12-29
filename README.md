<div align="center">

# Baixador de Cursos PPR

_Baixe, organize e pesquise o material dos cursos do Padre Paulo Ricardo._

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Selenium](https://img.shields.io/badge/Selenium-43B02A?style=for-the-badge&logo=selenium&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white)
[![Licença MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-green?style=for-the-badge)](LICENSE)

🇧🇷 Português | [🇺🇸 English](en.md)

</div>

## Sobre

Este projeto é um conjunto completo de ferramentas para **baixar, organizar e
pesquisar** o material dos cursos de
[padrepauloricardo.org](https://padrepauloricardo.org), com um coletor (web
scraper) e um gerenciador de banco de dados.

Ele é formado pelos seguintes componentes:

1. **Baixador de linha de comando (`main.py`):** ponto de entrada para
   baixar os cursos. Usa a classe do coletor para entrar no site e buscar o
   conteúdo.
2. **Interface gráfica (`interface.py`):** uma janela (CustomTkinter) para colar
   os links dos cursos, escolher a pasta, acompanhar o progresso e parar o
   download. Pode ser empacotada como um único `.exe` para Windows.
3. **Coletor (`scraper.py`):** a classe `ColetorDeCursos`. Automatiza o download
   dos áudios e dos textos das aulas usando o Selenium.
4. **Gerenciador de banco de dados (`database.py`):** indexa o conteúdo
   baixado em um banco SQLite, permitindo a busca textual em todas as aulas.

É um fork do [ppr-courses-downloader](https://github.com/Vitor-Padovani/ppr-courses-downloader), de [Vitor Azevedo Padovani](https://github.com/Vitor-Padovani).

![Janela do programa, com os links dos cursos, as opções e o botão de iniciar os downloads](docs/capa.webp)

## Funcionalidades

- Login por perguntas no terminal (e-mail e senha nunca são salvos em disco)
- Reaproveitamento da sessão por meio dos cookies salvos
- Seleção automática de perfil (sempre escolhe o primeiro)
- Download de conteúdo:
  + *Um único curso*
  + *Todos os cursos da plataforma*
- Salva o texto da aula em markdown (`.md`), mantendo a formatação do site
  (negrito, itálico, citações, links), com o título da aula e o curso
- Salva a apresentação de cada curso como `0. Apresentação do curso.md`
  (primeiro arquivo da pasta): link do curso, texto de apresentação, sumário com
  seções e aulas, e a lista dos arquivos do curso
- Nomes de arquivo padronizados: `N. Título`, sem zeros à esquerda, hifens ou
  sublinhados, para o texto e o áudio da aula (mesmo nome, `.md` e `.mp3`) e
  para os PDFs
- Modo `--apenas-textos`: baixa somente os textos que faltam em uma pasta já
  baixada
- Download dos áudios das aulas
- Download dos materiais de estudo em PDF oferecidos em algumas aulas (salvos
  em `materiais/` dentro de cada pasta de curso, com o nome "N. nome.pdf", em
  que N é o número da aula; PDFs idênticos anexados a várias aulas são guardados
  uma única vez)
- Detecta cursos já baixados e pergunta antes de substituí-los
- Deixa o navegador na página de cursos ao terminar
- Criação de um banco SQLite local
- Busca textual em todos os textos
- Classificação dos cursos pela frequência de um termo

## Instalação

### Requisitos

#### Bibliotecas Python

- `selenium`
- `beautifulsoup4`
- `markdownify`
- `questionary`
- `customtkinter`
- `pyinstaller` (para gerar o executável)
- `black` [dependência de desenvolvimento]

*Observação: `database.py` usa apenas a biblioteca padrão do Python
(sqlite3, argparse, pathlib).*

Também é preciso ter o Google Chrome instalado, pois o coletor o controla pelo
Selenium.

### Passo a passo

```bash
git clone https://github.com/davi-furtado/baixador-cursos-ppr.git
cd baixador-cursos-ppr
uv sync
```

### Com Docker

Em vez dos passos acima, com o [Docker](https://docs.docker.com/get-started/get-docker/) instalado, rode na pasta do projeto:

```bash
docker build -t baixador-cursos-ppr .
docker run --rm -it -v "${PWD}/dados:/dados" baixador-cursos-ppr --todos-os-cursos
```

Só a versão de terminal roda no Docker, com os mesmos comandos de [Baixando pelo terminal](#baixando-pelo-terminal). Os cursos, os cookies do login e o registro ficam na pasta `dados`.

## Como usar

### Login

Não existe arquivo de credenciais. Na primeira execução (ou sempre que a sessão
salva expirar), o programa pede o seu e-mail e a sua senha no terminal. A senha
fica oculta enquanto é digitada.

Depois de um login bem-sucedido, os cookies da sessão são salvos em
`cookies.json` e reutilizados automaticamente nas próximas execuções, então os
dados só são pedidos de novo quando a sessão expira.

Se o site mostrar a tela de perfis ("Quem está assistindo?") depois do login, o
primeiro perfil é selecionado automaticamente.

> [!WARNING]
> O `cookies.json` dá acesso à sua conta sem senha. Mantenha-o em sigilo e nunca
> o envie ao repositório (ele deve estar no `.gitignore`).

### Interface gráfica

```bash
uv run interface.py
```

- **Links dos cursos:** um por linha (`https://padrepauloricardo.org/cursos/...`).
  Deixe vazio para baixar todos os cursos.
- **Baixar:** `Tudo` (textos, áudios e materiais) ou `Apenas textos` (somente os
  textos em Markdown que faltam e o índice do curso, nos cursos que já estão
  completos).
- **Cursos existentes:** `Continuar e pular` mantém o que você já tem e baixa só
  o que falta; `Substituir` apaga as pastas dos cursos existentes e os baixa
  novamente (pede confirmação).
- **Salvar em:** a pasta dos cursos. Ela é lembrada em `configuracoes.json`, ao
  lado do programa.
- **Parar:** termina a etapa atual e para. Os cursos inacabados são retomados na
  próxima execução com `Continuar e pular`.

Se não houver um `cookies.json` válido ao lado do programa, uma janela pede o
seu e-mail e a sua senha (usados apenas para entrar, nunca salvos). O Chrome
precisa estar instalado.

#### Gerando o executável

```bash
uv run pyinstaller --noconsole --onefile --clean --name baixador-cursos-ppr --icon assets/icon.ico --collect-all customtkinter --collect-all selenium interface.py
```

O programa é criado em `dist\baixador-cursos-ppr.exe`. O `cookies.json` e o
`configuracoes.json` ficam na mesma pasta do `.exe`.

### Baixando pelo terminal

Use o `main.py` para baixar os cursos no seu computador (a pasta padrão é
`baixados/`).

#### Baixar TODOS os cursos

```bash
uv run main.py --todos-os-cursos
```

#### Baixar apenas os textos das aulas

```bash
uv run main.py --apenas-textos
```

Percorre todos os cursos e salva, em markdown, o texto das aulas que ainda não
têm um arquivo `.md`. Áudios, PDFs e arquivos já baixados não são alterados.

#### Baixar UM curso

```bash
uv run main.py --curso https://padrepauloricardo.org/cursos/link-do-curso
```

Se o curso já foi baixado (ou só em parte), o programa avisa e pergunta se você
quer substituí-lo. Responder "não" mantém os arquivos existentes.

#### Cursos que já existem

Quando você usa `--todos-os-cursos` e alguns cursos já estão em `baixados/`, você
escolhe o que fazer com eles:

- **Terminar de baixar:** pula os cursos completos e baixa só os que faltam ou
  estão incompletos.
- **Baixar tudo e substituir:** substitui todos os cursos existentes.
- **Perguntar para cada curso existente:** pergunta, um a um, se deve
  substituir.

> ⚠ Substituir um curso **apaga a pasta dele** e o baixa novamente.

Um curso é considerado *completo* quando a pasta dele tem um arquivo
`.completo`, criado ao final do download. Pastas sem esse arquivo (um download
interrompido, ou cursos baixados com uma versão antiga) são tratadas como
*incompletas*.

Os materiais em PDF têm o próprio marcador, `.materiais`. Ao terminar um curso
sem esse marcador (baixado por uma versão antiga, ou interrompido), o programa
também revisita as aulas cujo texto já existe, apenas para buscar os PDFs.

Quando o download termina, o navegador fica aberto na página de cursos.

### Banco de dados e busca

Depois de baixar os cursos, use o `database.py` para indexar o conteúdo e
fazer buscas.

#### Passo 1: importar os cursos baixados

Varre a pasta de downloads e indexa os textos e os dados dos áudios em
`cursos.db`.

```bash
# Supondo que 'baixados' é a sua pasta de cursos
uv run database.py importar baixados
```

#### Passo 2: buscar um termo

Busca uma palavra ou expressão em **todas** as aulas baixadas.

```bash
uv run database.py buscar "virtude"
```

*A saída lista as aulas encontradas com o curso, o título, o número de palavras
e o número de ocorrências.*

Para limitar a busca a um único curso, informe o ID dele (veja `listar`):

```bash
uv run database.py buscar "virtude" --curso 3
```

#### Buscar e classificar cursos

Descubra quais cursos mais tratam de um assunto (ordenados pela frequência).

```bash
uv run database.py buscar "tomismo" --cursos
```

#### Listar os cursos indexados

```bash
uv run database.py listar
```

#### Mostrar as aulas de um curso

```bash
uv run database.py mostrar 3
```

#### Ver as estatísticas do banco

Total de palavras, de aulas e os maiores cursos.

```bash
uv run database.py estatisticas
```

## Aviso

Esta ferramenta é apenas para **uso pessoal**.
Baixe somente conteúdo que você já tem o direito de acessar.
Respeite os Termos de Serviço da plataforma e os direitos autorais.

## Desenvolvimento

O código é formatado com o `black`, instalado pelo `uv sync`.

### Como funciona

1. **Coletor (`main.py` + `scraper.py`)**:
   + Entra no site (usando os cookies salvos quando possível), seleciona o
     primeiro perfil e obtém as URLs dos cursos.
   + Percorre as aulas, baixando os arquivos `.mp3` e extraindo o texto para
     arquivos `.md`.
   + Salva os arquivos em uma pasta por curso, com o nome tirado da URL do curso
     (ex.: `baixados/link-do-curso/1. Título da aula.md`).
   + Cria um arquivo `.completo` na pasta do curso quando ele termina.

2. **Gerenciador de banco de dados (`database.py`)**:
   + **Importação:** lê cada pasta de curso dentro da pasta escolhida.
   + **Indexação:** lê os arquivos `.md` e guarda o conteúdo em uma tabela
     virtual do SQLite (FTS5) para buscas rápidas.
   + **Consulta:** permite descobrir exatamente em quais aulas um assunto foi
     mencionado (com base no texto da aula).

### Registro (log)

Todas as operações de download, com horários, avisos e erros, são guardadas em
`baixados/registro.txt`. O script também imprime o registro no console quando o
`MODO_DEPURACAO` está ativo.

### Estrutura

Gerada com o [PyleTree](https://github.com/davi-furtado/pyletree) (`pyletree -git -d -n`); os comentários foram acrescentados à mão:

```text
baixador-cursos-ppr/
├── assets/
│   ├── icon.ico
│   ├── logo.png
│   └── logo.svg
├── docs/
│   └── capa.webp
├── .dockerignore
├── .editorconfig
├── .gitattributes
├── .gitignore
├── .python-version
├── database.py   # banco de dados e busca
├── Dockerfile    # imagem Docker
├── en.md         # este README em inglês
├── interface.py  # interface gráfica
├── LICENSE
├── main.py       # download pelo terminal
├── pyproject.toml
├── README.md
├── scraper.py    # coletor: entra no site e baixa as aulas
└── uv.lock
```

## Histórico de versões

Ainda não há versões publicadas. Todas as mudanças estão no [histórico de commits](https://github.com/davi-furtado/baixador-cursos-ppr/commits/main).

### Vindo de uma versão anterior (em inglês)

| Antes | Agora |
| --- | --- |
| `main.py --all-courses` | `main.py --todos-os-cursos` |
| `main.py --texts-only` | `main.py --apenas-textos` |
| `main.py --course LINK` | `main.py --curso LINK` |
| `database.py import/list/show/search/stats` | `database.py importar/listar/mostrar/buscar/estatisticas` |

- A pasta `downloads/`, a pasta escolhida na interface (`settings.json`) e o
  `cookies.json` continuam sendo reconhecidos.
- Os marcadores `.complete` e `.materials` são renomeados automaticamente para
  `.completo` e `.materiais`.
- O banco agora é o `cursos.db`, com tabelas em português. O antigo `courses.db`
  não é lido: rode o comando `importar` novamente.

## Como contribuir

Encontrou um erro ou tem uma ideia? Abra uma [issue](https://github.com/davi-furtado/baixador-cursos-ppr/issues). Para enviar uma mudança:

1. Faça um [fork](https://github.com/davi-furtado/baixador-cursos-ppr/fork) do repositório.
2. Crie um branch: `git checkout -b minha-mudanca`.
3. Faça o commit: `git commit -m "Descreva a mudança"`.
4. Envie o branch: `git push origin minha-mudanca`.
5. Abra um pull request.

## Autores

- [Vitor Azevedo Padovani](https://github.com/Vitor-Padovani): autor do projeto original
- [Davi Reis Furtado](https://github.com/davi-furtado): interface gráfica, download dos PDFs, textos em Markdown e índice de cada curso

## Licença

Distribuído sob a licença MIT. Veja o arquivo [LICENSE](LICENSE).
