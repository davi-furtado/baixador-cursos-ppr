"""
Gerenciador do Banco de Dados de Cursos
Aplicação de linha de comando para organizar e pesquisar o material dos cursos,
incluindo os textos e os áudios das aulas.
"""

import sqlite3
import os
import re
from pathlib import Path
from datetime import datetime
from typing import Any, Dict, List, Tuple, Optional
import argparse


class BancoDeCursos:
    """Gerencia o banco SQLite com o material dos cursos."""

    def __init__(self, caminho_banco: str = "cursos.db") -> None:
        """Abre a conexão com o banco e cria as tabelas, se preciso."""
        self.caminho_banco: str = caminho_banco
        self.conexao: sqlite3.Connection = sqlite3.connect(caminho_banco)
        self.conexao.row_factory = sqlite3.Row
        self.cursor: sqlite3.Cursor = self.conexao.cursor()
        self._criar_tabelas()

    def _criar_tabelas(self) -> None:
        """Cria o esquema do banco."""
        self.cursor.executescript("""
            CREATE TABLE IF NOT EXISTS cursos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL UNIQUE,
                apelido TEXT NOT NULL UNIQUE,
                total_aulas INTEGER DEFAULT 0,
                criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS aulas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                curso_id INTEGER NOT NULL,
                numero_aula INTEGER NOT NULL,
                titulo TEXT NOT NULL,
                caminho_texto TEXT,
                caminho_audio TEXT,
                conteudo_texto TEXT,
                total_palavras INTEGER DEFAULT 0,
                criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (curso_id) REFERENCES cursos(id),
                UNIQUE(curso_id, numero_aula)
            );

            CREATE INDEX IF NOT EXISTS idx_curso_apelido ON cursos(apelido);
            CREATE INDEX IF NOT EXISTS idx_aula_curso ON aulas(curso_id);
            CREATE INDEX IF NOT EXISTS idx_aula_titulo ON aulas(titulo);

            CREATE VIRTUAL TABLE IF NOT EXISTS aulas_fts USING fts5(
                titulo, conteudo_texto, content='aulas', content_rowid='id'
            );

            CREATE TRIGGER IF NOT EXISTS aulas_ai AFTER INSERT ON aulas BEGIN
                INSERT INTO aulas_fts(rowid, titulo, conteudo_texto)
                VALUES (new.id, new.titulo, new.conteudo_texto);
            END;

            CREATE TRIGGER IF NOT EXISTS aulas_ad AFTER DELETE ON aulas BEGIN
                DELETE FROM aulas_fts WHERE rowid = old.id;
            END;

            CREATE TRIGGER IF NOT EXISTS aulas_au AFTER UPDATE ON aulas BEGIN
                UPDATE aulas_fts SET titulo = new.titulo, conteudo_texto = new.conteudo_texto
                WHERE rowid = new.id;
            END;
        """)
        self.conexao.commit()

    def _ultimo_id(self) -> int:
        """Devolve o id da última linha inserida (o sqlite3 o tipa como int | None)."""
        id_linha = self.cursor.lastrowid
        if id_linha is None:
            raise RuntimeError("O INSERT não gerou um id de linha")
        return id_linha

    def adicionar_curso(self, nome: str, apelido: str) -> int:
        """Adiciona um curso ao banco."""
        try:
            self.cursor.execute(
                "INSERT INTO cursos (nome, apelido) VALUES (?, ?)", (nome, apelido)
            )
            self.conexao.commit()
            return self._ultimo_id()
        except sqlite3.IntegrityError:
            # O curso já existe: devolve o id atual
            self.cursor.execute("SELECT id FROM cursos WHERE apelido = ?", (apelido,))
            return self.cursor.fetchone()[0]

    def adicionar_aula(
        self,
        curso_id: int,
        numero_aula: int,
        titulo: str,
        caminho_texto: Optional[str],
        caminho_audio: Optional[str],
        conteudo_texto: Optional[str],
    ) -> int:
        """Adiciona uma aula ao banco."""
        total_palavras = len(conteudo_texto.split()) if conteudo_texto else 0

        try:
            self.cursor.execute(
                """
                INSERT INTO aulas
                (curso_id, numero_aula, titulo, caminho_texto, caminho_audio,
                 conteudo_texto, total_palavras)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    curso_id,
                    numero_aula,
                    titulo,
                    caminho_texto,
                    caminho_audio,
                    conteudo_texto,
                    total_palavras,
                ),
            )
            self.conexao.commit()

            # Atualiza a contagem de aulas do curso
            self.cursor.execute(
                """
                UPDATE cursos SET total_aulas = (
                    SELECT COUNT(*) FROM aulas WHERE curso_id = ?
                ) WHERE id = ?
            """,
                (curso_id, curso_id),
            )
            self.conexao.commit()

            return self._ultimo_id()
        except sqlite3.IntegrityError:
            print(f"A aula {numero_aula} já existe no curso {curso_id}")
            return -1

    def buscar_cursos(self, termo: Optional[str] = None) -> List[sqlite3.Row]:
        """Busca cursos por um termo."""
        if termo:
            self.cursor.execute(
                """
                SELECT * FROM cursos
                WHERE nome LIKE ? OR apelido LIKE ?
                ORDER BY nome
            """,
                (f"%{termo}%", f"%{termo}%"),
            )
        else:
            self.cursor.execute("SELECT * FROM cursos ORDER BY nome")
        return self.cursor.fetchall()

    def buscar_aulas(
        self, termo: str, curso_id: Optional[int] = None
    ) -> List[sqlite3.Row]:
        """Busca textual nos títulos e textos das aulas."""
        if curso_id:
            self.cursor.execute(
                """
                SELECT a.*, c.nome as nome_curso, c.apelido as apelido_curso,
                       (LENGTH(a.conteudo_texto) - LENGTH(REPLACE(LOWER(a.conteudo_texto), LOWER(?), ''))) / LENGTH(?) as ocorrencias
                FROM aulas_fts
                JOIN aulas a ON aulas_fts.rowid = a.id
                JOIN cursos c ON a.curso_id = c.id
                WHERE aulas_fts MATCH ? AND a.curso_id = ?
                ORDER BY ocorrencias DESC, rank
            """,
                (termo, termo, termo, curso_id),
            )
        else:
            self.cursor.execute(
                """
                SELECT a.*, c.nome as nome_curso, c.apelido as apelido_curso,
                       (LENGTH(a.conteudo_texto) - LENGTH(REPLACE(LOWER(a.conteudo_texto), LOWER(?), ''))) / LENGTH(?) as ocorrencias
                FROM aulas_fts
                JOIN aulas a ON aulas_fts.rowid = a.id
                JOIN cursos c ON a.curso_id = c.id
                WHERE aulas_fts MATCH ?
                ORDER BY ocorrencias DESC, rank
            """,
                (termo, termo, termo),
            )
        return self.cursor.fetchall()

    def buscar_cursos_por_termo(self, termo: str) -> List[sqlite3.Row]:
        """Busca cursos e os ordena pela frequência do termo nas aulas."""
        self.cursor.execute(
            """
            SELECT c.*,
                   COUNT(DISTINCT a.id) as aulas_encontradas,
                   SUM((LENGTH(a.conteudo_texto) - LENGTH(REPLACE(LOWER(a.conteudo_texto), LOWER(?), ''))) / LENGTH(?)) as total_ocorrencias
            FROM cursos c
            JOIN aulas a ON c.id = a.curso_id
            JOIN aulas_fts ON a.id = aulas_fts.rowid
            WHERE aulas_fts MATCH ?
            GROUP BY c.id
            ORDER BY total_ocorrencias DESC, aulas_encontradas DESC
        """,
            (termo, termo, termo),
        )
        return self.cursor.fetchall()

    def obter_aulas_do_curso(self, curso_id: int) -> List[sqlite3.Row]:
        """Obtém todas as aulas de um curso."""
        self.cursor.execute(
            """
            SELECT * FROM aulas
            WHERE curso_id = ?
            ORDER BY numero_aula
        """,
            (curso_id,),
        )
        return self.cursor.fetchall()

    def obter_estatisticas(self) -> Dict[str, Any]:
        """Obtém as estatísticas do banco."""
        self.cursor.execute("SELECT COUNT(*) as total FROM cursos")
        total_cursos = self.cursor.fetchone()["total"]

        self.cursor.execute("SELECT COUNT(*) as total FROM aulas")
        total_aulas = self.cursor.fetchone()["total"]

        self.cursor.execute("SELECT SUM(total_palavras) as total FROM aulas")
        total_palavras = self.cursor.fetchone()["total"] or 0

        self.cursor.execute("""
            SELECT c.nome, COUNT(a.id) as quantidade_aulas
            FROM cursos c
            LEFT JOIN aulas a ON c.id = a.curso_id
            GROUP BY c.id
            ORDER BY quantidade_aulas DESC
            LIMIT 5
        """)
        maiores_cursos = self.cursor.fetchall()

        return {
            "total_cursos": total_cursos,
            "total_aulas": total_aulas,
            "total_palavras": total_palavras,
            "maiores_cursos": maiores_cursos,
        }

    def fechar(self) -> None:
        """Fecha a conexão com o banco."""
        self.conexao.close()


class ImportadorDeCursos:
    """Importa os arquivos dos cursos para o banco."""

    def __init__(self, banco: BancoDeCursos) -> None:
        self.banco: BancoDeCursos = banco

    @staticmethod
    def _gerar_apelido(texto: str) -> str:
        """Converte o texto para o formato usado em URLs (slug)."""
        texto = texto.lower().strip()
        texto = re.sub(r"[^\w\s-]", "", texto)
        texto = re.sub(r"[-\s]+", "-", texto)
        return texto

    @staticmethod
    def _interpretar_nome(nome_arquivo: str) -> Tuple[Optional[int], str]:
        """Extrai o número e o título da aula do nome do arquivo."""
        # Remove a extensão
        nome = os.path.splitext(nome_arquivo)[0]

        # Tenta extrair o número da aula (ex.: "01.Título" ou "01-Título")
        achado = re.match(r"^(\d+)[.\-_](.+)$", nome)
        if achado:
            numero_aula = int(achado.group(1))
            titulo = achado.group(2).replace("_", " ").strip()
            return numero_aula, titulo

        return None, nome.replace("_", " ").strip()

    def importar_pasta(self, caminho_raiz: str, detalhado: bool = True) -> None:
        """Importa todos os cursos de uma pasta."""
        raiz = Path(caminho_raiz)

        if not raiz.exists():
            print(f"Pasta não encontrada: {caminho_raiz}")
            return

        # Encontra as pastas dos cursos
        pastas_de_cursos = [p for p in raiz.iterdir() if p.is_dir()]

        print(f"{len(pastas_de_cursos)} pastas de cursos encontradas")
        print("=" * 60)

        for pasta_curso in sorted(pastas_de_cursos):
            self._importar_curso(pasta_curso, detalhado)

        print("\nImportação concluída!")

    def _importar_curso(self, caminho_curso: Path, detalhado: bool) -> None:
        """Importa a pasta de um curso."""
        nome_curso = caminho_curso.name.replace("-", " ").replace("_", " ").title()
        apelido_curso = self._gerar_apelido(caminho_curso.name)

        if detalhado:
            print(f"\nImportando: {nome_curso}")

        curso_id = self.banco.adicionar_curso(nome_curso, apelido_curso)

        # Encontra os arquivos de texto e de áudio
        # A apresentação do curso não é uma aula
        arquivos_texto = [
            f
            for f in caminho_curso.glob("*.md")
            if f.name
            not in (
                "0. Apresentação do curso.md",
                "0. Apresentação_do_curso.md",
                "Apresentação_do_curso.md",
            )
        ]
        arquivos_audio = list(caminho_curso.glob("*.mp3"))

        # Relaciona cada número de aula aos seus arquivos
        mapa_de_aulas: Dict[Optional[int], Dict[str, Any]] = {}

        # Processa os arquivos de texto
        for arquivo_texto in arquivos_texto:
            numero_aula, titulo = self._interpretar_nome(arquivo_texto.name)
            if numero_aula not in mapa_de_aulas:
                mapa_de_aulas[numero_aula] = {"titulo": titulo}
            mapa_de_aulas[numero_aula]["texto"] = arquivo_texto

        # Processa os arquivos de áudio
        for arquivo_audio in arquivos_audio:
            numero_aula, _ = self._interpretar_nome(arquivo_audio.name)
            if numero_aula not in mapa_de_aulas:
                mapa_de_aulas[numero_aula] = {"titulo": ""}
            mapa_de_aulas[numero_aula]["audio"] = arquivo_audio

        # Importa as aulas
        quantidade_importada = 0
        for numero_aula in sorted(
            mapa_de_aulas.keys(), key=lambda x: x if x is not None else -1
        ):
            dados_aula = mapa_de_aulas[numero_aula]

            # Lê o texto da aula, se houver
            conteudo_texto: Optional[str] = None
            if "texto" in dados_aula:
                try:
                    with open(dados_aula["texto"], "r", encoding="utf-8") as f:
                        conteudo_texto = f.read()
                except Exception as e:
                    print(f"  Erro ao ler {dados_aula['texto'].name}: {e}")

            caminho_texto = str(dados_aula.get("texto", ""))
            caminho_audio = str(dados_aula.get("audio", ""))

            aula_id = self.banco.adicionar_aula(
                curso_id=curso_id,
                numero_aula=numero_aula if numero_aula is not None else 0,
                titulo=dados_aula.get("titulo", "Sem título"),
                caminho_texto=caminho_texto if caminho_texto else None,
                caminho_audio=caminho_audio if caminho_audio else None,
                conteudo_texto=conteudo_texto,
            )

            if aula_id > 0:
                quantidade_importada += 1

        if detalhado:
            print(f"  ✓ {quantidade_importada} aulas importadas")


def mostrar_cursos(
    cursos: List[sqlite3.Row], mostrar_ocorrencias: bool = False
) -> None:
    """Mostra a lista de cursos."""
    if not cursos:
        print("Nenhum curso encontrado.")
        return

    if mostrar_ocorrencias:
        print("\n" + "=" * 100)
        print(
            f"{'ID':<5} {'Nome do curso':<45} {'Aulas':<10} {'Com o termo':<12} {'Ocorrências':<12}"
        )
        print("=" * 100)

        for curso in cursos:
            encontradas = (
                curso["aulas_encontradas"] if "aulas_encontradas" in curso.keys() else 0
            )
            total = (
                int(curso["total_ocorrencias"])
                if "total_ocorrencias" in curso.keys()
                else 0
            )
            print(
                f"{curso['id']:<5} {curso['nome']:<45} {curso['total_aulas']:<10} "
                f"{encontradas:<12} {total:<12}"
            )
    else:
        print("\n" + "=" * 80)
        print(f"{'ID':<5} {'Nome do curso':<40} {'Aulas':<10} {'Apelido':<25}")
        print("=" * 80)

        for curso in cursos:
            print(
                f"{curso['id']:<5} {curso['nome']:<40} {curso['total_aulas']:<10} {curso['apelido']:<25}"
            )

    print("=" * (100 if mostrar_ocorrencias else 80))


def mostrar_aulas(
    aulas: List[sqlite3.Row],
    mostrar_curso: bool = True,
    mostrar_ocorrencias: bool = False,
) -> None:
    """Mostra a lista de aulas."""
    if not aulas:
        print("Nenhuma aula encontrada.")
        return

    if mostrar_curso:
        if mostrar_ocorrencias:
            print("\n" + "=" * 110)
            print(
                f"{'#':<4} {'Curso':<30} {'Título da aula':<50} {'Palavras':<10} {'Ocorr.':<8}"
            )
            print("=" * 110)

            for aula in aulas:
                nome_curso = (
                    aula["nome_curso"] if "nome_curso" in aula.keys() else "N/D"
                )
                ocorrencias = (
                    int(aula["ocorrencias"]) if "ocorrencias" in aula.keys() else 0
                )
                print(
                    f"{aula['numero_aula']:<4} {nome_curso[:29]:<30} "
                    f"{aula['titulo'][:49]:<50} {aula['total_palavras']:<10} {ocorrencias:<8}"
                )
        else:
            print("\n" + "=" * 100)
            print(f"{'#':<4} {'Curso':<30} {'Título da aula':<50} {'Palavras':<10}")
            print("=" * 100)

            for aula in aulas:
                nome_curso = (
                    aula["nome_curso"] if "nome_curso" in aula.keys() else "N/D"
                )
                print(
                    f"{aula['numero_aula']:<4} {nome_curso[:29]:<30} "
                    f"{aula['titulo'][:49]:<50} {aula['total_palavras']:<10}"
                )

        print("=" * (110 if mostrar_ocorrencias else 100))
    else:
        # Sem a coluna do curso
        print("\n" + "=" * 80)
        print(f"{'#':<4} {'Título da aula':<60} {'Palavras':<10}")
        print("=" * 80)

        for aula in aulas:
            print(
                f"{aula['numero_aula']:<4} {aula['titulo'][:59]:<60} {aula['total_palavras']:<10}"
            )

        print("=" * 80)


def mostrar_estatisticas(estatisticas: Dict[str, Any]) -> None:
    """Mostra as estatísticas do banco."""
    print("\n" + "=" * 60)
    print("ESTATÍSTICAS DO BANCO DE DADOS")
    print("=" * 60)
    total_palavras = f"{estatisticas['total_palavras']:,}".replace(",", ".")
    print(f"Total de cursos:    {estatisticas['total_cursos']}")
    print(f"Total de aulas:     {estatisticas['total_aulas']}")
    print(f"Total de palavras:  {total_palavras}")

    if estatisticas["maiores_cursos"]:
        print("\nOs 5 cursos com mais aulas:")
        for i, curso in enumerate(estatisticas["maiores_cursos"], 1):
            print(f"  {i}. {curso['nome']}: {curso['quantidade_aulas']} aulas")

    print("=" * 60)


def main() -> None:
    """Aplicação principal de linha de comando."""
    analisador = argparse.ArgumentParser(
        description="Gerenciador do banco de cursos - organize e pesquise o material"
    )

    subcomandos = analisador.add_subparsers(dest="comando", help="Comandos disponíveis")

    # Comando importar
    cmd_importar = subcomandos.add_parser(
        "importar", help="Importa os cursos de uma pasta"
    )
    cmd_importar.add_argument("caminho", help="Pasta que contém as pastas dos cursos")
    cmd_importar.add_argument(
        "-s", "--silencioso", action="store_true", help="Modo silencioso"
    )

    # Comando listar
    cmd_listar = subcomandos.add_parser("listar", help="Lista todos os cursos")
    cmd_listar.add_argument("-b", "--busca", help="Busca cursos por um termo")

    # Comando mostrar
    cmd_mostrar = subcomandos.add_parser("mostrar", help="Mostra as aulas de um curso")
    cmd_mostrar.add_argument("curso_id", type=int, help="ID do curso")

    # Comando buscar
    cmd_buscar = subcomandos.add_parser("buscar", help="Busca no texto das aulas")
    cmd_buscar.add_argument("termo", help="Termo a buscar")
    cmd_buscar.add_argument(
        "-c", "--curso", type=int, help="Limita a um curso específico (ID)"
    )
    cmd_buscar.add_argument(
        "--cursos",
        action="store_true",
        help="Mostra os cursos ordenados pela frequência do termo",
    )

    # Comando estatisticas
    subcomandos.add_parser("estatisticas", help="Mostra as estatísticas do banco")

    argumentos = analisador.parse_args()

    # Abre o banco
    banco = BancoDeCursos()

    try:
        if argumentos.comando == "importar":
            importador = ImportadorDeCursos(banco)
            importador.importar_pasta(
                argumentos.caminho, detalhado=not argumentos.silencioso
            )

        elif argumentos.comando == "listar":
            cursos = banco.buscar_cursos(argumentos.busca)
            mostrar_cursos(cursos)

        elif argumentos.comando == "mostrar":
            aulas = banco.obter_aulas_do_curso(argumentos.curso_id)
            mostrar_aulas(aulas, mostrar_curso=False)

        elif argumentos.comando == "buscar":
            if argumentos.cursos:
                # Mostra os cursos ordenados pela frequência do termo
                cursos = banco.buscar_cursos_por_termo(argumentos.termo)
                mostrar_cursos(cursos, mostrar_ocorrencias=True)
                print(f"\n{len(cursos)} cursos encontrados com '{argumentos.termo}'")
            else:
                # Mostra as aulas com ocorrências
                aulas = banco.buscar_aulas(argumentos.termo, argumentos.curso)
                mostrar_aulas(aulas, mostrar_curso=True, mostrar_ocorrencias=True)
                print(f"\n{len(aulas)} aulas encontradas com '{argumentos.termo}'")

        elif argumentos.comando == "estatisticas":
            estatisticas = banco.obter_estatisticas()
            mostrar_estatisticas(estatisticas)

        else:
            analisador.print_help()

    finally:
        banco.fechar()


if __name__ == "__main__":
    main()
