<div align="center">

# PPR Course Downloader

_Download, organize and search the material from Father Paulo Ricardo's courses._

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Selenium](https://img.shields.io/badge/Selenium-43B02A?style=for-the-badge&logo=selenium&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white)
[![License MIT](https://img.shields.io/badge/license-MIT-green?style=for-the-badge)](LICENSE)

[🇧🇷 Português](README.md) | 🇺🇸 English

</div>

## About

A set of tools to **download, organize and search** the material of the courses at [padrepauloricardo.org](https://padrepauloricardo.org), a Brazilian Catholic course platform. The program and the courses are in Portuguese.

1. **Command-line downloader (`main.py`):** the entry point to download courses.
2. **Graphical interface (`interface.py`):** a CustomTkinter window to paste course links, choose the folder, follow the progress and stop the download. It can be packaged as a single `.exe` for Windows.
3. **Scraper (`scraper.py`):** the `ColetorDeCursos` class, which downloads the audio and text of the lessons using Selenium.
4. **Database manager (`database.py`):** indexes the downloaded content in SQLite, so you can search the text of every lesson.

It is a fork of [ppr-courses-downloader](https://github.com/Vitor-Padovani/ppr-courses-downloader), by [Vitor Azevedo Padovani](https://github.com/Vitor-Padovani).

![Program window, with the course links, the options and the button to start the downloads](docs/capa.webp)

## Features

- Login prompt in the terminal; e-mail and password are never saved to disk.
- Session reuse through saved cookies, and automatic selection of the first profile.
- Download of a single course or of every course on the platform.
- Lesson text saved as Markdown, keeping the website's formatting, with an index for each course.
- Lesson audio and PDF study materials, with standardized file names.
- `--apenas-textos` mode, which downloads only the missing texts.
- Detection of courses already downloaded, asking before replacing them.
- Local SQLite database, with full-text search and course ranking by term frequency.

## Installation

### Requirements

- Python 3.15 or later
- [uv](https://docs.astral.sh/uv/)
- Google Chrome, which the scraper controls through Selenium

### Steps

```bash
git clone https://github.com/davi-furtado/baixador-cursos-ppr.git
cd baixador-cursos-ppr
uv sync
```

### With Docker

Instead of the steps above, with [Docker](https://docs.docker.com/get-started/get-docker/) installed, run this in the project folder:

```bash
docker build -t baixador-cursos-ppr .
docker run --rm -it -v "${PWD}/dados:/dados" baixador-cursos-ppr --todos-os-cursos
```

Only the terminal version runs in Docker, with the same commands as in [Downloading from the terminal](#downloading-from-the-terminal). The courses, the login cookies and the log are kept in the `dados` folder.

## Usage

### Login

There is no credentials file. On the first run, or whenever the saved session expires, the program asks for your e-mail and password. After that, the session cookies are saved in `cookies.json` and reused.

> [!WARNING]
> `cookies.json` gives access to your account without a password. Keep it secret and never commit it.

### Graphical interface

```bash
uv run interface.py
```

Paste one course link per line, or leave it empty to download every course. Choose between everything or only the texts, and between resuming or replacing the courses you already have.

To build the executable:

```bash
uv run pyinstaller --noconsole --onefile --clean --name baixador-cursos-ppr --icon assets/icon.ico --collect-all customtkinter --collect-all selenium interface.py
```

### Downloading from the terminal

```bash
uv run main.py --todos-os-cursos                                          # every course
uv run main.py --apenas-textos                                            # only the missing texts
uv run main.py --curso https://padrepauloricardo.org/cursos/link-do-curso # a single course
```

Files go to `baixados/`. If courses already exist there, you choose whether to finish the incomplete ones, replace everything or decide one by one.

> [!CAUTION]
> Replacing a course **deletes its folder** and downloads it again.

### Database and search

```bash
uv run database.py importar baixados          # index the downloaded courses
uv run database.py buscar "virtude"           # search every lesson
uv run database.py buscar "virtude" --curso 3 # search a single course
uv run database.py buscar "tomismo" --cursos  # rank courses by frequency
uv run database.py listar                     # list the indexed courses
uv run database.py mostrar 3                  # show the lessons of a course
uv run database.py estatisticas               # database statistics
```

## Notice

This tool is for **personal use** only. Download only content you already have the right to access. Respect the platform's Terms of Service and copyright.

## Development

The code is formatted with `black`, installed by `uv sync`.

- The scraper visits each lesson, saves the `.mp3` and `.md` files in one folder per course and creates a `.completo` file when the course is finished.
- The database manager reads the `.md` files and stores them in a SQLite virtual table (FTS5) for fast searches.
- Every download operation is logged in `baixados/registro.txt`.

### Structure

Generated with [PyleTree](https://github.com/davi-furtado/pyletree) (`pyletree -git -d -n`); the comments were added by hand:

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
├── database.py   # database and search
├── Dockerfile    # Docker image
├── en.md
├── interface.py  # graphical interface
├── LICENSE
├── main.py       # download from the terminal
├── pyproject.toml
├── README.md     # this README in Portuguese
├── scraper.py    # scraper: signs in to the website and downloads the lessons
└── uv.lock
```

## Release history

There are no published releases yet. Every change is in the [commit history](https://github.com/davi-furtado/baixador-cursos-ppr/commits/main).

If you used the earlier version, with English commands, see the [conversion table](README.md#vindo-de-uma-versão-anterior-em-inglês) (in Portuguese).

## Contributing

Found a bug or have an idea? Open an [issue](https://github.com/davi-furtado/baixador-cursos-ppr/issues). To send a change:

1. [Fork](https://github.com/davi-furtado/baixador-cursos-ppr/fork) the repository.
2. Create a branch: `git checkout -b my-change`.
3. Commit your change: `git commit -m "Describe the change"`.
4. Push the branch: `git push origin my-change`.
5. Open a pull request.

## Authors

- [Vitor Azevedo Padovani](https://github.com/Vitor-Padovani): author of the original project
- [Davi Reis Furtado](https://github.com/davi-furtado): graphical interface, PDF downloads, Markdown texts and the index of each course

## License

Distributed under the MIT license. See the [LICENSE](LICENSE) file.
