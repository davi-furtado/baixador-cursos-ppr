from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import TimeoutException

from bs4 import BeautifulSoup
from markdownify import markdownify
import re
from datetime import datetime

import time
import threading
import hashlib
import unicodedata
import json
import os
import shutil
from collections.abc import Callable
from typing import Literal
from urllib.parse import quote, urljoin, urlparse

import questionary

URL_LOGIN = "https://padrepauloricardo.org/entrar"
URL_CURSOS = "https://padrepauloricardo.org/cursos"
TRECHO_URL_PERFIL = "quem-esta-assistindo"

# Pasta padrão dos cursos (e o nome usado pelas versões anteriores)
PASTA_CURSOS = "baixados"
PASTA_CURSOS_ANTIGA = "downloads"

# Gravado dentro da pasta de um curso quando todas as aulas foram processadas
MARCADOR_COMPLETO = ".completo"

# Subpasta do curso onde ficam os materiais em pdf
PASTA_MATERIAIS = "materiais"
# Pasta temporária onde os pdfs de uma aula são baixados antes de serem movidos
PASTA_TEMPORARIA = ".baixando"
# Gravado na pasta do curso quando os materiais de todas as aulas foram processados
MARCADOR_MATERIAIS = ".materiais"

# Nomes dos marcadores nas versões anteriores: são renomeados quando encontrados
MARCADORES_ANTIGOS = {
    MARCADOR_COMPLETO: ".complete",
    MARCADOR_MATERIAIS: ".materials",
}

# Apresentação de um curso, salva na pasta dele
ARQUIVO_APRESENTACAO = "0. Apresentação do curso.md"
# Nomes usados por versões anteriores, removidos quando o índice é gravado
ARQUIVOS_APRESENTACAO_ANTIGOS = (
    "0. Apresentação_do_curso.md",
    "Apresentação_do_curso.md",
)

SituacaoCurso = Literal["novo", "parcial", "completo"]
PoliticaExistentes = Literal["continuar", "substituir_todos", "perguntar"]


def pasta_de_cursos(base: str = "") -> str:
    """
    Pasta dos cursos dentro de `base`. Quem já tem a pasta das versões
    anteriores continua usando a mesma.
    """
    nova = os.path.join(base, PASTA_CURSOS)
    antiga = os.path.join(base, PASTA_CURSOS_ANTIGA)
    if not os.path.isdir(nova) and os.path.isdir(antiga):
        return antiga
    return nova


class DownloadInterrompido(Exception):
    """O usuário pediu para parar (ou cancelou o login)."""


class ColetorDeCursos:
    def __init__(
        self,
        pasta_base: str | None = None,
        arquivo_cookies: str = "cookies.json",
        ao_registrar: Callable[[str], None] | None = None,
        ao_progredir: Callable[[float, str], None] | None = None,
        fornecer_credenciais: Callable[[], tuple[str, str] | None] | None = None,
        evento_parar: threading.Event | None = None,
        manter_navegador_aberto: bool = True,
        modo_depuracao: bool = True,
    ) -> None:
        """
        pasta_base: pasta dos cursos (padrão: ./baixados).
        ao_registrar / ao_progredir / fornecer_credenciais / evento_parar
        permitem que uma interface gráfica acompanhe, responda e interrompa o
        trabalho; sem eles o coletor imprime e pergunta no terminal.
        """
        self.ao_registrar = ao_registrar
        self.ao_progredir = ao_progredir
        self.fornecer_credenciais = fornecer_credenciais
        self.evento_parar = evento_parar
        # (índice do item atual, número de itens), usado para informar o progresso
        self.posicao_progresso: tuple[int, int] = (0, 1)
        self.TEMPO_MAXIMO_ESPERA: int = 10
        self.TEMPO_MINIMO_ESPERA: int = 3
        self.MODO_DEPURACAO: bool = modo_depuracao
        self.email: str = ""
        self.senha: str = ""

        self.pasta_base: str = os.path.abspath(pasta_base or pasta_de_cursos())
        self.pasta_atual: str = self.pasta_base  # Pasta de download em uso
        self.arquivo_registro: str = os.path.join(self.pasta_base, "registro.txt")

        # Cria a pasta dos cursos, se não existir
        os.makedirs(self.pasta_base, exist_ok=True)

        # Inicia o arquivo de registro
        self._iniciar_arquivo_registro()

        opcoes_chrome = Options()
        opcoes_chrome.add_experimental_option(
            "prefs",
            {
                "download.default_directory": self.pasta_base,
                "download.prompt_for_download": False,
                "download.directory_upgrade": True,
                "safebrowsing.enabled": True,
            },
        )
        # Mantém o navegador aberto (na página de cursos) quando o script termina
        opcoes_chrome.add_experimental_option("detach", manter_navegador_aberto)

        self.navegador: webdriver.Chrome = webdriver.Chrome(options=opcoes_chrome)
        self.arquivo_cookies: str = arquivo_cookies
        # pasta de materiais -> hashes dos pdfs que ela já contém
        self._hashes_materiais: dict[str, set[str]] = {}

        self.registrar("=" * 40)
        self.registrar("Sistema iniciado")
        self.registrar("=" * 40)

    def _iniciar_arquivo_registro(self) -> None:
        """Escreve o cabeçalho da sessão no arquivo de registro"""
        with open(self.arquivo_registro, "a", encoding="utf-8") as f:
            f.write(f"\n\n{'='*40}\n")
            f.write(f"NOVA SESSÃO - {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}\n")
            f.write(f"{'='*40}\n\n")

    def registrar(
        self,
        mensagem: str,
        excecao: Exception | None = None,
        nivel: str = "INFO",
    ) -> None:
        """
        Registra mensagens com data e hora

        Args:
            mensagem: Mensagem a registrar
            excecao: Objeto da exceção (opcional)
            nivel: Nível do registro (INFO, AVISO, ERRO, SUCESSO)
        """
        horario = datetime.now().strftime("%H:%M:%S")

        # Define o prefixo conforme o nível
        prefixos = {"INFO": "->", "AVISO": "! ", "ERRO": "X ", "SUCESSO": "✓ "}
        prefixo = prefixos.get(nivel, "->")

        # Formata a mensagem
        if excecao:
            linha = f"[{horario}] {prefixo} {mensagem} | Exceção: {str(excecao)}"
        else:
            linha = f"[{horario}] {prefixo} {mensagem}"

        # Mostra no console se o modo de depuração estiver ativo
        if self.MODO_DEPURACAO:
            print(linha)

        if self.ao_registrar:
            self.ao_registrar(linha)

        # Salva no arquivo
        try:
            with open(self.arquivo_registro, "a", encoding="utf-8") as f:
                f.write(linha + "\n")
        except Exception as e:
            print(f"Erro ao salvar o registro: {e}")

    def pedir_credenciais(self) -> None:
        """Pede e-mail e senha (na interface ou no terminal)."""
        if self.fornecer_credenciais:
            credenciais = self.fornecer_credenciais()
            if not credenciais or not all(credenciais):
                raise DownloadInterrompido("Login cancelado.")
            self.email, self.senha = credenciais
            return
        email: str | None = questionary.text("E-mail:").ask()
        senha: str | None = questionary.password("Senha:").ask()
        if not email or not senha:  # None significa que a pergunta foi cancelada
            raise SystemExit("Login cancelado.")
        self.email = email
        self.senha = senha

    def verificar_parada(self) -> None:
        """Levanta DownloadInterrompido se o usuário pediu para parar."""
        if self.evento_parar and self.evento_parar.is_set():
            raise DownloadInterrompido("Interrompido pelo usuário")

    def informar_progresso(self, feitos: int, total: int, mensagem: str) -> None:
        """Progresso geral (0 a 1) a partir do item atual e do trabalho nele."""
        if not self.ao_progredir:
            return
        indice, quantidade = self.posicao_progresso
        geral = (indice + feitos / max(total, 1)) / max(quantidade, 1)
        self.ao_progredir(min(geral, 1.0), mensagem)

    def fechar(self) -> None:
        """Fecha o navegador."""
        try:
            self.navegador.quit()
        except Exception:
            pass

    def salvar_cookies(self) -> None:
        """Guarda os cookies em um arquivo JSON"""
        with open(self.arquivo_cookies, "w", encoding="utf-8") as arquivo:
            json.dump(self.navegador.get_cookies(), arquivo)
        self.registrar("Cookies salvos com sucesso", nivel="SUCESSO")

    def carregar_cookies(self) -> bool:
        """Carrega os cookies do arquivo e os adiciona ao navegador"""
        if not os.path.exists(self.arquivo_cookies):
            self.registrar("Arquivo de cookies não encontrado", nivel="AVISO")
            return False

        with open(self.arquivo_cookies, "r") as arquivo:
            cookies = json.load(arquivo)

        for cookie in cookies:
            self.navegador.add_cookie(cookie)

        self.registrar("Cookies carregados com sucesso", nivel="SUCESSO")
        return True

    def selecionar_primeiro_perfil(self) -> None:
        """Se o site mostrar a tela de perfis, clica sempre no primeiro."""
        if TRECHO_URL_PERFIL not in self.navegador.current_url:
            return
        self.registrar("Tela de seleção de perfil detectada. Escolhendo o primeiro")
        primeiro_perfil = WebDriverWait(self.navegador, 10).until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, "button.profile-gate__tile"))
        )
        primeiro_perfil.click()
        WebDriverWait(self.navegador, 10).until(
            lambda d: TRECHO_URL_PERFIL not in d.current_url
        )
        self.registrar("Perfil selecionado", nivel="SUCESSO")

    def esta_logado(self) -> bool:
        url = self.navegador.current_url.lower()
        return "entrar" not in url and TRECHO_URL_PERFIL not in url

    def entrar(self, url_login: str) -> None:
        """Faz login usando os cookies ou as credenciais digitadas"""
        self.registrar(f"Iniciando o login em: {url_login}")

        self.navegador.get(url_login)
        self.navegador.maximize_window()

        # Tenta o login com os cookies (se ainda forem válidos)
        if self.carregar_cookies():
            self.navegador.get(url_login)
            time.sleep(3)
            self.selecionar_primeiro_perfil()
            if self.esta_logado():
                self.salvar_cookies()  # guarda também o perfil escolhido
                self.registrar("Login feito com os cookies salvos", nivel="SUCESSO")
                return
            else:
                self.registrar("Cookies inválidos. Fazendo login manual", nivel="AVISO")

        # Login manual
        self.pedir_credenciais()
        self.registrar("Preenchendo os dados de login")
        campo_email = WebDriverWait(self.navegador, self.TEMPO_MAXIMO_ESPERA).until(
            EC.presence_of_element_located((By.ID, "inputEmail"))
        )
        campo_email.send_keys(self.email)

        campo_senha = WebDriverWait(self.navegador, self.TEMPO_MAXIMO_ESPERA).until(
            EC.presence_of_element_located((By.ID, "inputPassword"))
        )
        campo_senha.send_keys(self.senha + Keys.ENTER)

        time.sleep(5)
        self.selecionar_primeiro_perfil()

        if not self.esta_logado():
            raise RuntimeError("Falha no login: ainda na página de login/perfil")

        self.salvar_cookies()
        self.registrar("Login manual concluído com sucesso", nivel="SUCESSO")

    def baixar_audio_da_aula(self) -> bool:
        """Inicia o download do áudio da aula. True se o botão foi clicado."""
        try:
            self.registrar("Procurando o botão de áudio")
            WebDriverWait(self.navegador, self.TEMPO_MAXIMO_ESPERA).until(
                EC.presence_of_element_located(
                    (By.XPATH, "//*[contains(text(), 'Áudio d')]")
                )
            )
            botao_audio = self.navegador.find_element(
                By.XPATH, "//*[contains(text(), 'Áudio d')]"
            )
            botao_audio.click()
            self.registrar("Download do áudio iniciado", nivel="SUCESSO")
            return True
        except Exception as e:
            self.registrar("Botão de áudio não encontrado", e, nivel="ERRO")
            return False

    def definir_pasta_de_download(self, caminho: str) -> None:
        """Muda a pasta onde o Chrome salva os novos downloads."""
        self.navegador.execute_cdp_cmd(
            "Page.setDownloadBehavior",
            {"behavior": "allow", "downloadPath": caminho},
        )

    @staticmethod
    def esperar_downloads(pasta: str, esperados: int = 0, limite: int = 60) -> bool:
        """
        Espera até a pasta ter pelo menos `esperados` arquivos prontos e nenhum
        incompleto (.crdownload). Contar os arquivos é importante porque o Chrome
        pode ainda não ter criado o .crdownload logo após o clique.
        """
        prazo = time.time() + limite
        while time.time() < prazo:
            nomes = os.listdir(pasta)
            incompleto = any(n.endswith(".crdownload") for n in nomes)
            if not incompleto and len(nomes) >= esperados:
                return True
            time.sleep(0.5)
        return False

    @staticmethod
    def sha256_do_arquivo(caminho: str) -> str:
        resumo = hashlib.sha256()
        with open(caminho, "rb") as f:
            for bloco in iter(lambda: f.read(1 << 20), b""):
                resumo.update(bloco)
        return resumo.hexdigest()

    def hashes_dos_materiais(self, pasta_materiais: str) -> set[str]:
        """Hashes dos pdfs que já estão na pasta (calculados uma vez por execução)."""
        if pasta_materiais not in self._hashes_materiais:
            self._hashes_materiais[pasta_materiais] = {
                self.sha256_do_arquivo(os.path.join(pasta_materiais, nome))
                for nome in os.listdir(pasta_materiais)
                if os.path.isfile(os.path.join(pasta_materiais, nome))
            }
        return self._hashes_materiais[pasta_materiais]

    @staticmethod
    def caminho_unico(pasta: str, nome: str) -> str:
        """pasta/nome, ou pasta/nome (2) etc. quando o nome já está em uso."""
        base, extensao = os.path.splitext(nome)
        caminho = os.path.join(pasta, nome)
        contador = 2
        while os.path.exists(caminho):
            caminho = os.path.join(pasta, f"{base} ({contador}){extensao}")
            contador += 1
        return caminho

    def prefixo_numero_da_aula(self, nome_aula: str) -> str:
        """Número da aula como aparece no nome do arquivo de texto ("34.")."""
        return self.nome_do_texto(nome_aula).split(" ", 1)[0]

    def guardar_materiais(
        self, pasta_temporaria: str, pasta_materiais: str, prefixo: str = ""
    ) -> None:
        """
        Move os pdfs baixados para a pasta de materiais, com o nome "N. <nome>",
        sendo N o número da aula. Um pdf cujo conteúdo já está lá é descartado;
        um pdf diferente com um nome já existente recebe um novo nome em vez de
        sobrescrever o anterior.
        """
        conhecidos = self.hashes_dos_materiais(pasta_materiais)
        removidos = 0
        for nome in sorted(os.listdir(pasta_temporaria)):
            caminho = os.path.join(pasta_temporaria, nome)
            if nome.endswith(".crdownload") or not os.path.isfile(caminho):
                continue
            resumo = self.sha256_do_arquivo(caminho)
            if resumo in conhecidos:
                os.remove(caminho)
                removidos += 1
                continue
            base, extensao = os.path.splitext(nome)
            base = re.sub(r"\.(docx?|pptx?|xlsx?)$", "", base, flags=re.I)
            nome_final = self.limpar_nome(base) + extensao
            if prefixo:
                nome_final = f"{prefixo} {nome_final}"
            shutil.move(caminho, self.caminho_unico(pasta_materiais, nome_final))
            conhecidos.add(resumo)
        if removidos:
            self.registrar(f"{removidos} pdf(s) já baixado(s) foram ignorados")

    def baixar_materiais_da_aula(self, nome_aula: str = "") -> None:
        """
        Baixa os materiais em PDF de uma aula em <curso>/materiais.

        Os materiais são oferecidos por aula e o mesmo PDF costuma estar anexado
        a várias aulas, por isso arquivos com conteúdo já presente são ignorados.
        Cada aula baixa primeiro em uma pasta temporária, para que arquivos com o
        mesmo nome nunca se sobrescrevam.
        """
        pasta_curso = self.pasta_atual
        pasta_temporaria = os.path.join(pasta_curso, PASTA_TEMPORARIA)
        try:
            self.registrar("Procurando links de download")

            # Uma aula sem materiais não tem a lista 'download-content'
            try:
                secao = WebDriverWait(self.navegador, self.TEMPO_MINIMO_ESPERA).until(
                    EC.presence_of_element_located((By.ID, "download-content"))
                )
            except TimeoutException:
                self.registrar("Esta aula não tem materiais para baixar")
                return

            links_pdf = [
                link
                for link in secao.find_elements(By.TAG_NAME, "a")
                if "(pdf)" in (link.get_attribute("textContent") or "")
            ]
            if not links_pdf:
                self.registrar("Esta aula não tem materiais em pdf")
                return
            esperados = len({link.get_attribute("href") for link in links_pdf})

            # O download do áudio (iniciado antes) precisa terminar primeiro: o
            # Chrome poderia salvá-lo na pasta temporária
            self.esperar_downloads(pasta_curso, limite=120)

            pasta_materiais = os.path.join(pasta_curso, PASTA_MATERIAIS)
            os.makedirs(pasta_materiais, exist_ok=True)
            shutil.rmtree(pasta_temporaria, ignore_errors=True)
            os.makedirs(pasta_temporaria)

            self.definir_pasta_de_download(pasta_temporaria)
            try:
                for pdf in links_pdf:
                    titulo = (pdf.get_attribute("textContent") or "").strip()
                    # Clique via JS: o link pode estar fora da área visível
                    self.navegador.execute_script("arguments[0].click();", pdf)
                    self.registrar(
                        f"Download do pdf iniciado: {titulo}", nivel="SUCESSO"
                    )
                    time.sleep(0.5)

                if not self.esperar_downloads(pasta_temporaria, esperados):
                    self.registrar(
                        "Os downloads dos pdfs não terminaram a tempo", nivel="AVISO"
                    )
            finally:
                self.definir_pasta_de_download(pasta_curso)

            prefixo = self.prefixo_numero_da_aula(nome_aula) if nome_aula else ""
            self.guardar_materiais(pasta_temporaria, pasta_materiais, prefixo)

        except Exception as e:
            self.registrar(
                "Não foi possível baixar os materiais em pdf", e, nivel="ERRO"
            )
        finally:
            shutil.rmtree(pasta_temporaria, ignore_errors=True)

    def higienizar_nome_de_arquivo(self, nome_arquivo: str) -> str:
        """Remove os caracteres inválidos do nome de arquivo"""
        nome_arquivo = re.sub(r'[<>:"/\\|?*]', "", nome_arquivo)
        nome_arquivo = nome_arquivo.strip()
        return nome_arquivo[:200]  # Limita o tamanho do nome

    def limpar_nome(self, nome: str) -> str:
        """Nome sem hifens e sublinhados: eles viram espaços simples."""
        nome = self.higienizar_nome_de_arquivo(nome)
        return " ".join(nome.replace("-", " ").replace("_", " ").split())

    def nome_padrao(self, nome_aula: str) -> str:
        """
        Nome do arquivo (sem extensão) de uma aula: "N. Título", em que N não tem
        zeros à esquerda e o título não tem hifens nem sublinhados. Uma aula sem
        número recebe 0.
        """
        texto = self.limpar_nome(nome_aula)
        # "1.5 Foo" é um título, não o número 1
        achado = re.match(r"^(\d+)\.(?!\d)\s*(.*)$", texto)
        if achado:
            nome = f"{int(achado.group(1))}. {achado.group(2)}".rstrip()
            if not achado.group(2):
                nome += " Sem título"
        else:
            nome = f"0. {texto}".rstrip() if texto else "0. Sem título"
        # O índice do curso tem o seu próprio arquivo
        if nome + ".md" == ARQUIVO_APRESENTACAO:
            nome += " (aula)"
        return nome

    def nome_do_texto(self, nome_aula: str) -> str:
        """Nome do arquivo .md de uma aula ("34. O valor da sinceridade.md")."""
        return self.nome_padrao(nome_aula) + ".md"

    def nome_do_audio(self, nome_aula: str) -> str:
        """Nome do áudio de uma aula: o mesmo do texto, com .mp3."""
        return self.nome_padrao(nome_aula) + ".mp3"

    @staticmethod
    def chave_natural(nome: str) -> list:
        """Chave de ordenação que coloca "2." antes de "10."."""
        return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", nome)]

    @staticmethod
    def html_para_markdown(elemento, url_base: str) -> str:
        """
        Converte o html do texto de uma aula em markdown, mantendo a formatação
        do site (negrito, itálico, citações, listas, links...). Links relativos
        viram absolutos para continuarem funcionando fora do site.
        """
        for tag in elemento(["script", "style"]):
            tag.decompose()
        for link in elemento.find_all("a", href=True):
            link["href"] = urljoin(url_base, link["href"])
        texto = markdownify(str(elemento), heading_style="ATX", bullets="-")
        texto = texto.replace("\xa0", " ")
        # Linhas em branco podem ter espaços no fim; nunca mais de uma linha vazia
        texto = re.sub(r"[ \t]+\n", "\n", texto)
        return re.sub(r"\n{3,}", "\n\n", texto).strip()

    def salvar_texto_da_aula(self, numero_aula: int, nome_aula: str) -> bool:
        """Salva o texto da aula em um arquivo markdown. True se foi salvo."""
        try:
            self.registrar("Iniciando a extração do texto da aula")

            # Espera a div lesson-content__text carregar
            WebDriverWait(self.navegador, self.TEMPO_MAXIMO_ESPERA).until(
                EC.presence_of_element_located((By.CLASS_NAME, "lesson-content__text"))
            )

            # O artigo é preenchido depois que o contêiner aparece
            try:
                WebDriverWait(self.navegador, self.TEMPO_MINIMO_ESPERA).until(
                    lambda d: d.execute_script(
                        "var a = document.querySelector('.lesson-content__text article.editor');"
                        " return !!a && a.textContent.trim().length > 0;"
                    )
                )
            except TimeoutException:
                self.registrar(
                    "O artigo da aula está vazio ou não carregou", nivel="AVISO"
                )

            self.registrar("Conteúdo da aula carregado, processando o HTML")

            sopa = BeautifulSoup(self.navegador.page_source, "html.parser")
            conteudo_aula = sopa.find("div", class_="lesson-content__text")
            if not conteudo_aula:
                self.registrar("Div lesson-content__text não encontrada", nivel="ERRO")
                return False

            elemento_titulo = conteudo_aula.find("h2", class_="lesson-text__title")
            titulo = (
                elemento_titulo.get_text(strip=True)
                if elemento_titulo
                else nome_aula or "aula_sem_titulo"
            )
            self.registrar(f"Título extraído: {titulo}")

            elemento_tema = conteudo_aula.find("span", class_="lesson-text__theme")
            curso = elemento_tema.get_text(strip=True) if elemento_tema else ""

            elemento_descricao = conteudo_aula.find(
                "div", class_="lesson-text__description"
            )
            descricao = (
                self.html_para_markdown(elemento_descricao, self.navegador.current_url)
                if elemento_descricao
                else ""
            )

            artigo = conteudo_aula.find("article", class_="editor")
            if not artigo:
                self.registrar("Conteúdo do artigo não encontrado", nivel="ERRO")
                return False
            conteudo = self.html_para_markdown(artigo, self.navegador.current_url)
            if not conteudo and not descricao:
                self.registrar(
                    "O texto da aula está vazio, não foi salvo", nivel="AVISO"
                )
                return False

            # Número da aula como o site mostra ("34."); senão, a posição
            achado_numero = re.match(r"\s*(\d+)\.(?!\d)", nome_aula)
            numero = int(achado_numero.group(1)) if achado_numero else numero_aula

            cabecalho = "\n".join(
                [
                    "---",
                    f"titulo: {json.dumps(titulo, ensure_ascii=False)}",
                    f"curso: {json.dumps(curso, ensure_ascii=False)}",
                    f"aula: {numero}",
                    f"url: {json.dumps(self.navegador.current_url)}",
                    "---",
                ]
            )
            partes = [cabecalho, f"# {titulo}"]
            if curso:
                partes.append(f"**Curso:** {curso}")
            if descricao:
                partes.append(descricao)
            if conteudo:
                partes.append("---")
                partes.append(conteudo)
            texto_completo = "\n\n".join(partes) + "\n"

            self.registrar(f"Texto convertido: {len(conteudo)} caracteres de markdown")

            nome_arquivo = self.nome_do_texto(nome_aula)
            caminho_arquivo = os.path.join(self.pasta_atual, nome_arquivo)
            with open(caminho_arquivo, "w", encoding="utf-8") as f:
                f.write(texto_completo)

            self.registrar(f"Texto salvo em: {nome_arquivo}", nivel="SUCESSO")
            return True

        except Exception as e:
            self.registrar("Erro ao baixar o texto da aula", e, nivel="ERRO")
            return False

    def renomear_audio_novo(
        self, pasta_curso: str, antes: set[str], nome_aula: str
    ) -> None:
        """
        O Chrome salva o áudio com o nome enviado pelo servidor (com acentos e
        numeração quebrados). Renomeia o que foi baixado para esta aula com o
        nome do texto dela. `antes` é o conteúdo da pasta antes de o download
        começar. Chame apenas quando o download do áudio foi iniciado.
        """

        def audios_novos() -> list[str]:
            return [
                n
                for n in os.listdir(pasta_curso)
                if n.endswith(".mp3") and n not in antes
            ]

        # Espera o arquivo aparecer e o download terminar
        prazo = time.time() + 180
        while time.time() < prazo:
            incompleto = any(n.endswith(".crdownload") for n in os.listdir(pasta_curso))
            if audios_novos() and not incompleto:
                break
            time.sleep(0.5)

        achados = audios_novos()
        if len(achados) != 1:
            self.registrar(
                f"{len(achados)} áudio(s) novo(s) na aula '{nome_aula}', não renomeado",
                nivel="AVISO",
            )
            return

        origem = os.path.join(pasta_curso, achados[0])
        destino = os.path.join(pasta_curso, self.nome_do_audio(nome_aula))
        for tentativa in range(2):
            try:
                if os.path.exists(destino):
                    # Já baixado em uma execução anterior
                    os.remove(origem)
                    self.registrar(
                        f"O áudio já existe, duplicata removida: {achados[0]}"
                    )
                else:
                    os.rename(origem, destino)
                    self.registrar(f"Áudio renomeado: {os.path.basename(destino)}")
                return
            except OSError as e:
                if tentativa == 0:
                    time.sleep(1)  # ex.: o antivírus ainda está lendo o arquivo
                else:
                    self.registrar(
                        f"Não foi possível renomear o áudio {achados[0]}",
                        e,
                        nivel="AVISO",
                    )

    def ler_pagina_do_curso(self) -> dict:
        """
        Lê a página do curso aberta no navegador: título, link, texto de
        apresentação e as seções com suas aulas.
        """
        url = self.navegador.current_url
        sopa = BeautifulSoup(self.navegador.page_source, "html.parser")

        elemento_titulo = sopa.select_one(".banner__title")
        elemento_resumo = sopa.select_one("p.banner__description")
        elemento_conteudo = sopa.select_one(".course-description-content")

        def ler_aula(link) -> dict:
            elemento_nome = link.select_one(".class__title")
            elemento_duracao = link.select_one(".class__duration")
            return {
                "nome": (
                    " ".join(elemento_nome.get_text(" ").split())
                    if elemento_nome
                    else ""
                ),
                "url": urljoin(url, link.get("href", "")),
                "duracao": (
                    elemento_duracao.get_text(strip=True) if elemento_duracao else ""
                ),
            }

        # As aulas de uma seção ficam dentro do bloco "category" dela; cursos sem
        # seções têm as aulas diretamente na lista
        secoes: list[dict] = []
        conteiner = sopa.select_one("#classes")
        for elemento in conteiner.find_all(True, recursive=False) if conteiner else []:
            classes_css = elemento.get("class", [])
            if "category" in classes_css:
                titulo_secao = elemento.select_one(".category__title")
                duracao_secao = elemento.select_one(".category__duration")
                secoes.append(
                    {
                        "titulo": (
                            titulo_secao.get_text(strip=True) if titulo_secao else ""
                        ),
                        "duracao": (
                            duracao_secao.get_text(strip=True) if duracao_secao else ""
                        ),
                        "aulas": [
                            ler_aula(link)
                            for link in elemento.find_all("a", class_="class")
                        ],
                    }
                )
            elif elemento.name == "a" and "class" in classes_css:
                if not secoes or secoes[-1]["titulo"]:
                    secoes.append({"titulo": "", "duracao": "", "aulas": []})
                secoes[-1]["aulas"].append(ler_aula(elemento))

        return {
            "url": url,
            "curso": elemento_titulo.get_text(strip=True) if elemento_titulo else "",
            "resumo": (
                self.html_para_markdown(elemento_resumo, url) if elemento_resumo else ""
            ),
            "conteudo": (
                self.html_para_markdown(elemento_conteudo, url)
                if elemento_conteudo
                else ""
            ),
            "secoes": secoes,
        }

    def gravar_indice_do_curso(self, pasta_curso: str, info: dict) -> bool:
        """
        Grava ARQUIVO_APRESENTACAO na pasta do curso: link, apresentação, sumário
        (seções e aulas) e os arquivos do curso.
        O "0" no nome faz dele o primeiro arquivo da pasta.
        """
        try:
            for nome_antigo in ARQUIVOS_APRESENTACAO_ANTIGOS:
                antigo = os.path.join(pasta_curso, nome_antigo)
                if os.path.exists(antigo):
                    os.remove(antigo)

            nomes = sorted(os.listdir(pasta_curso), key=self.chave_natural)
            textos = [
                n for n in nomes if n.endswith(".md") and n != ARQUIVO_APRESENTACAO
            ]
            audios = [n for n in nomes if n.endswith(".mp3")]
            pasta_materiais = os.path.join(pasta_curso, PASTA_MATERIAIS)
            materiais = (
                sorted(
                    (
                        n
                        for n in os.listdir(pasta_materiais)
                        if os.path.isfile(os.path.join(pasta_materiais, n))
                    ),
                    key=self.chave_natural,
                )
                if os.path.isdir(pasta_materiais)
                else []
            )

            def link(rotulo: str, caminho: str) -> str:
                rotulo = rotulo.replace("[", "(").replace("]", ")")
                return f"[{rotulo}]({quote(caminho)})"

            # O áudio de uma aula tem o mesmo nome do texto
            audio_por_base = {os.path.splitext(a)[0]: a for a in audios}

            url = info["url"]
            curso = info["curso"]
            partes = [
                "\n".join(
                    [
                        "---",
                        f"titulo: {json.dumps('Apresentação do curso', ensure_ascii=False)}",
                        f"curso: {json.dumps(curso, ensure_ascii=False)}",
                        f"url: {json.dumps(url)}",
                        "---",
                    ]
                ),
                "# Apresentação do curso",
            ]
            if curso:
                partes.append(f"**Curso:** {curso}")
            partes.append(f"**Link do curso:** <{url}>")
            if info["resumo"]:
                partes.append(info["resumo"])
            if info["conteudo"]:
                partes.append("---")
                partes.append(info["conteudo"])

            if info["secoes"]:
                partes.append("## Sumário")
            for secao in info["secoes"]:
                if secao["titulo"]:
                    cabecalho = f"### {secao['titulo']}"
                    if secao["duracao"]:
                        cabecalho += f" ({secao['duracao']})"
                    partes.append(cabecalho)
                linhas = []
                for aula in secao["aulas"]:
                    nome_texto = self.nome_do_texto(aula["nome"])
                    item = (
                        link(aula["nome"], nome_texto)
                        if nome_texto in textos
                        else aula["nome"]
                    )
                    if aula["duracao"]:
                        item += f" · {aula['duracao']}"
                    audio = audio_por_base.get(os.path.splitext(nome_texto)[0])
                    if audio:
                        item += f" · {link('áudio', audio)}"
                    linhas.append(f"- {item}")
                partes.append("\n".join(linhas))

            partes.append("## Arquivos do curso")
            for cabecalho, arquivos, prefixo in (
                (f"Textos ({len(textos)})", textos, ""),
                (f"Áudios ({len(audios)})", audios, ""),
                (f"Materiais ({len(materiais)})", materiais, PASTA_MATERIAIS + "/"),
            ):
                if arquivos:
                    partes.append(f"### {cabecalho}")
                    partes.append(
                        "\n".join(f"- {link(n, prefixo + n)}" for n in arquivos)
                    )

            with open(
                os.path.join(pasta_curso, ARQUIVO_APRESENTACAO), "w", encoding="utf-8"
            ) as f:
                f.write("\n\n".join(partes) + "\n")
            self.registrar("Apresentação e índice do curso salvos", nivel="SUCESSO")
            return True
        except Exception as e:
            self.registrar(
                "Não foi possível salvar a apresentação do curso", e, nivel="ERRO"
            )
            return False

    def obter_material_da_aula(
        self,
        dados_aula: tuple[str, str],
        numero_aula: int,
        primeira_vez: bool = False,
    ) -> bool:
        """Abre a página da aula e baixa os materiais"""
        nome_aula = dados_aula[0]
        url_aula = dados_aula[1]

        self.registrar(f"Acessando a aula {numero_aula}: {url_aula}")
        self.navegador.get(url_aula)

        if primeira_vez:
            try:
                botao_avaliacao = WebDriverWait(
                    self.navegador, self.TEMPO_MINIMO_ESPERA
                ).until(
                    EC.element_to_be_clickable(
                        (By.CSS_SELECTOR, ".course-review__ask-later")
                    )
                )
                botao_avaliacao.click()
                self.registrar("Janela de avaliação fechada")
            except:
                pass

        # Deixa um download da aula anterior terminar antes de listar a pasta
        self.esperar_downloads(self.pasta_atual, limite=120)
        arquivos_antes = set(os.listdir(self.pasta_atual))
        audio_iniciado = self.baixar_audio_da_aula()
        texto_salvo = self.salvar_texto_da_aula(numero_aula, nome_aula)
        self.baixar_materiais_da_aula(nome_aula)
        if audio_iniciado:
            self.renomear_audio_novo(self.pasta_atual, arquivos_antes, nome_aula)
        return texto_salvo

    def obter_links_das_aulas(self, url_curso: str) -> list[tuple[str, str]]:
        """Obtém as URLs de todas as aulas de um curso"""
        self.registrar(f"Obtendo a lista de aulas do curso: {url_curso}")
        self.navegador.get(url_curso)

        # Espera as aulas carregarem
        WebDriverWait(self.navegador, self.TEMPO_MAXIMO_ESPERA).until(
            EC.presence_of_all_elements_located((By.ID, "course-classes"))
        )
        todas_as_aulas = self.navegador.find_elements(By.CSS_SELECTOR, "a.class")

        lista_de_aulas: list[tuple[str, str]] = []
        for elemento_aula in todas_as_aulas:
            href = elemento_aula.get_attribute("href")
            if not href:
                self.registrar("Ignorando aula sem link", nivel="AVISO")
                continue
            nome = elemento_aula.find_element(
                By.CSS_SELECTOR, ".class__title"
            ).text.strip()

            lista_de_aulas.append((nome, href))

        self.registrar(
            f"{len(lista_de_aulas)} aulas encontradas no curso", nivel="SUCESSO"
        )
        return lista_de_aulas

    @staticmethod
    def nome_do_curso_pela_url(url_curso: str) -> str:
        """Último trecho do caminho da URL do curso (usado como nome da pasta)."""
        nome = urlparse(url_curso).path.rstrip("/").split("/")[-1]
        if nome in ("", ".", ".."):
            raise ValueError(f"Não foi possível obter o nome do curso de: {url_curso}")
        return nome

    def pasta_do_curso(self, nome_curso: str) -> str:
        return os.path.join(self.pasta_base, nome_curso)

    @staticmethod
    def migrar_marcadores(pasta_curso: str) -> None:
        """Renomeia os marcadores deixados por versões anteriores."""
        for novo, antigo in MARCADORES_ANTIGOS.items():
            caminho_antigo = os.path.join(pasta_curso, antigo)
            if os.path.isfile(caminho_antigo):
                os.replace(caminho_antigo, os.path.join(pasta_curso, novo))

    def obter_situacao_do_curso(self, nome_curso: str) -> SituacaoCurso:
        """
        novo     -> sem pasta (ou pasta vazia)
        parcial  -> pasta com arquivos, mas sem o marcador de conclusão
        completo -> pasta com o marcador de conclusão
        """
        pasta_curso = self.pasta_do_curso(nome_curso)
        if not os.path.isdir(pasta_curso) or not os.listdir(pasta_curso):
            return "novo"
        self.migrar_marcadores(pasta_curso)
        if os.path.exists(os.path.join(pasta_curso, MARCADOR_COMPLETO)):
            return "completo"
        return "parcial"

    def confirmar_substituicao(self, nome_curso: str, situacao: SituacaoCurso) -> bool:
        """Pergunta se um curso que já existe deve ser substituído."""
        if situacao == "completo":
            mensagem = f'O curso "{nome_curso}" já foi baixado. Deseja substituí-lo?'
        else:
            mensagem = (
                f'O curso "{nome_curso}" foi baixado parcialmente. '
                "Deseja baixá-lo novamente (substituindo a pasta)?"
            )
        return bool(questionary.confirm(mensagem, default=False).unsafe_ask())

    def perguntar_politica(self, quantidade_existente: int) -> PoliticaExistentes:
        """Pergunta o que fazer com os cursos que já existem na pasta."""
        resposta: PoliticaExistentes = questionary.select(
            f"{quantidade_existente} curso(s) já existem na pasta de downloads. "
            "O que deseja fazer?",
            choices=[
                questionary.Choice(
                    "Terminar de baixar (cursos que faltam e aulas ausentes nos existentes)",
                    value="continuar",
                ),
                questionary.Choice(
                    "Baixar tudo e substituir os existentes", value="substituir_todos"
                ),
                questionary.Choice(
                    "Perguntar individualmente para cada curso existente",
                    value="perguntar",
                ),
            ],
        ).unsafe_ask()
        return resposta

    def deve_pular_existente(
        self, politica: PoliticaExistentes, nome_curso: str, situacao: SituacaoCurso
    ) -> bool:
        """Decide se um curso que já existe será pulado."""
        if politica == "perguntar":
            return not self.confirmar_substituicao(nome_curso, situacao)
        return False  # continuar e substituir_todos nunca pulam

    def _baixar_curso(self, url_curso: str, continuar: bool = False) -> None:
        """
        Baixa um curso.

        continuar=False: uma pasta existente é apagada e o curso é baixado do
        zero.
        continuar=True: uma pasta existente é mantida e só são baixadas as aulas
        cujo arquivo de texto está faltando.
        """
        nome_curso = self.nome_do_curso_pela_url(url_curso)
        pasta_curso = self.pasta_do_curso(nome_curso)

        if os.path.isdir(pasta_curso) and not continuar:
            self.registrar(f"Removendo a pasta existente: {pasta_curso}", nivel="AVISO")
            shutil.rmtree(pasta_curso)
        os.makedirs(pasta_curso, exist_ok=True)
        self.migrar_marcadores(pasta_curso)

        # O curso só volta a ficar completo quando esta execução terminar
        caminho_marcador = os.path.join(pasta_curso, MARCADOR_COMPLETO)
        if os.path.exists(caminho_marcador):
            os.remove(caminho_marcador)

        # O mesmo para os materiais. Lembra se uma execução anterior os terminou:
        # se não (versão antiga, execução interrompida), as aulas que já têm o
        # texto ainda precisam de uma passada para buscar os pdfs.
        marcador_materiais = os.path.join(pasta_curso, MARCADOR_MATERIAIS)
        materiais_prontos = os.path.exists(marcador_materiais)
        if materiais_prontos:
            os.remove(marcador_materiais)
        self._hashes_materiais.pop(os.path.join(pasta_curso, PASTA_MATERIAIS), None)

        # Atualiza a pasta de download em uso para este curso
        self.pasta_atual = pasta_curso

        self.registrar(f"Iniciando o download do curso: {nome_curso}")
        self.registrar(f"Pasta de destino: {pasta_curso}")

        # Muda a pasta de download do Chrome durante a execução
        self.definir_pasta_de_download(pasta_curso)

        dados_das_aulas = self.obter_links_das_aulas(url_curso)
        info_curso = self.ler_pagina_do_curso()

        # (posição no curso, dados da aula) das aulas que ainda faltam baixar
        todas_as_aulas = list(enumerate(dados_das_aulas, start=1))
        pendentes = todas_as_aulas
        if continuar:
            pendentes = [
                (indice, dados)
                for indice, dados in todas_as_aulas
                if not os.path.exists(
                    os.path.join(pasta_curso, self.nome_do_texto(dados[0]))
                )
            ]
            self.registrar(
                f"{len(dados_das_aulas) - len(pendentes)} de {len(dados_das_aulas)} "
                f"aulas já baixadas, {len(pendentes)} faltando"
            )

        textos_com_falha: list[str] = []
        for posicao, (indice, dados_aula) in enumerate(pendentes, start=1):
            self.verificar_parada()
            self.informar_progresso(
                posicao - 1,
                len(pendentes),
                f"{nome_curso}: aula {indice}/{len(dados_das_aulas)}",
            )
            self.registrar(f"Processando a aula {indice}/{len(dados_das_aulas)}")
            if not self.obter_material_da_aula(
                dados_aula, indice, primeira_vez=(posicao == 1)
            ):
                textos_com_falha.append(dados_aula[0])
            time.sleep(1)

        if continuar and not materiais_prontos:
            indices_pendentes = {indice for indice, _ in pendentes}
            for indice, dados_aula in todas_as_aulas:
                if indice in indices_pendentes:
                    continue  # os materiais já foram obtidos acima
                self.verificar_parada()
                self.registrar(
                    f"Buscando os materiais da aula {indice}/{len(dados_das_aulas)}"
                )
                self.navegador.get(dados_aula[1])
                self.baixar_materiais_da_aula(dados_aula[0])
                time.sleep(1)

        self.gravar_indice_do_curso(pasta_curso, info_curso)

        if textos_com_falha:
            # Sem marcador de conclusão: o curso fica "parcial" e uma nova
            # execução busca os textos que faltam
            self.registrar(
                f"{len(textos_com_falha)} texto(s) de aula não salvo(s), curso "
                f"deixado incompleto: {', '.join(textos_com_falha)}",
                nivel="ERRO",
            )
            return

        # Só chega aqui se o laço não foi interrompido por um erro
        for caminho in (caminho_marcador, marcador_materiais):
            with open(caminho, "w", encoding="utf-8"):
                pass

        self.registrar(f"Download do curso concluído: {nome_curso}", nivel="SUCESSO")

    def baixar_curso(self, url_curso: str) -> None:
        """Baixa um único curso, perguntando antes de substituir um existente."""
        nome_curso = self.nome_do_curso_pela_url(url_curso)
        situacao = self.obter_situacao_do_curso(nome_curso)

        if situacao != "novo" and not self.confirmar_substituicao(nome_curso, situacao):
            self.registrar(f"Curso existente mantido: {nome_curso}", nivel="AVISO")
            return

        self._baixar_curso(url_curso)

    def obter_links_dos_cursos(self, url_cursos: str) -> list[str | None]:
        """Obtém as URLs de todos os cursos da página de cursos"""
        self.registrar(f"Obtendo a lista de cursos em: {url_cursos}")
        self.navegador.get(url_cursos)

        # Espera os cursos carregarem
        WebDriverWait(self.navegador, self.TEMPO_MAXIMO_ESPERA).until(
            EC.presence_of_all_elements_located((By.CLASS_NAME, "course-card"))
        )

        links = self.navegador.find_elements(By.CLASS_NAME, "course-card")
        urls: list[str | None] = [link.get_attribute("href") for link in links]
        self.registrar(f"{len(urls)} cursos encontrados", nivel="SUCESSO")
        return urls

    def baixar_todos_os_cursos(
        self,
        url_cursos: str = URL_CURSOS,
        politica: PoliticaExistentes | None = None,
        urls_escolhidas: list[str] | None = None,
    ) -> None:
        """
        Baixa todos os cursos da plataforma (ou só os de urls_escolhidas).
        politica: o que fazer com os cursos existentes; se None, pergunta no
        terminal.
        """
        self.registrar("Iniciando o download de todos os cursos")
        urls_brutas: list[str | None] = (
            list(urls_escolhidas)
            if urls_escolhidas
            else self.obter_links_dos_cursos(url_cursos)
        )

        try:
            botao_cookies = WebDriverWait(
                self.navegador, self.TEMPO_MINIMO_ESPERA
            ).until(EC.element_to_be_clickable((By.ID, "c-p-bn")))
            botao_cookies.click()
            self.registrar("Aviso de cookies aceito")
        except:
            pass

        cursos: list[tuple[str, str]] = []
        for indice, url in enumerate(urls_brutas, start=1):
            if not url:
                self.registrar(f"Ignorando URL vazia do curso {indice}", nivel="AVISO")
                continue
            cursos.append((self.nome_do_curso_pela_url(url), url))

        existentes = [
            nome for nome, _ in cursos if self.obter_situacao_do_curso(nome) != "novo"
        ]
        if politica is None:
            politica = "substituir_todos"
            if existentes:
                politica = self.perguntar_politica(len(existentes))

        for indice, (nome_curso, url) in enumerate(cursos, start=1):
            self.verificar_parada()
            self.posicao_progresso = (indice - 1, len(cursos))
            self.informar_progresso(0, 1, f"Curso {indice}/{len(cursos)}: {nome_curso}")
            situacao = self.obter_situacao_do_curso(nome_curso)
            if situacao != "novo" and self.deve_pular_existente(
                politica, nome_curso, situacao
            ):
                self.registrar(
                    f"Curso {indice}/{len(cursos)} pulado: {nome_curso}",
                    nivel="AVISO",
                )
                continue

            self.registrar(f"Curso {indice}/{len(cursos)}: {nome_curso}")
            # "continuar" mantém as pastas existentes e só busca o que falta
            self._baixar_curso(
                url, continuar=(politica == "continuar" and situacao != "novo")
            )
            time.sleep(1)

        self.registrar("Download de todos os cursos concluído!", nivel="SUCESSO")

    def baixar_apenas_textos(
        self,
        url_cursos: str = URL_CURSOS,
        urls_escolhidas: list[str] | None = None,
    ) -> None:
        """
        Baixa apenas o texto em markdown das aulas que ainda não o têm, em todos
        os cursos. Áudios, pdfs e marcadores de conclusão não são alterados,
        então pode ser executado sobre uma pasta já baixada.
        """
        self.registrar("Iniciando o download apenas dos textos das aulas")
        urls = [
            u for u in (urls_escolhidas or self.obter_links_dos_cursos(url_cursos)) if u
        ]

        falhas: list[str] = []
        for indice, url in enumerate(urls, start=1):
            self.verificar_parada()
            self.posicao_progresso = (indice - 1, len(urls))
            nome_curso = self.nome_do_curso_pela_url(url)
            self.informar_progresso(0, 1, f"Curso {indice}/{len(urls)}: {nome_curso}")
            pasta_curso = self.pasta_do_curso(nome_curso)

            # Cursos não totalmente baixados precisam passar pelo download
            # normal, senão o áudio que falta seria dado como pronto
            if self.obter_situacao_do_curso(nome_curso) != "completo":
                self.registrar(
                    f"Curso não totalmente baixado, pulado: {nome_curso}",
                    nivel="AVISO",
                )
                continue
            self.pasta_atual = pasta_curso

            self.registrar(f"Curso {indice}/{len(urls)}: {nome_curso}")
            try:
                aulas = self.obter_links_das_aulas(url)
                info_curso = self.ler_pagina_do_curso()
                for numero, (nome_aula, url_aula) in enumerate(aulas, start=1):
                    self.verificar_parada()
                    self.informar_progresso(
                        numero - 1,
                        len(aulas),
                        f"{nome_curso}: aula {numero}/{len(aulas)}",
                    )
                    nome_arquivo = self.nome_do_texto(nome_aula)
                    if os.path.exists(os.path.join(pasta_curso, nome_arquivo)):
                        continue
                    self.registrar(f"Aula {numero}/{len(aulas)}: {nome_aula}")
                    self.navegador.get(url_aula)
                    if not self.salvar_texto_da_aula(numero, nome_aula):
                        falhas.append(f"{nome_curso}: {nome_aula}")
                    time.sleep(1)
                if not self.gravar_indice_do_curso(pasta_curso, info_curso):
                    falhas.append(f"{nome_curso}: apresentação do curso")
            except DownloadInterrompido:
                raise
            except Exception as e:
                self.registrar(f"Falha no curso: {nome_curso}", e, nivel="ERRO")
                falhas.append(f"{nome_curso}: curso")

        if falhas:
            self.registrar(f"{len(falhas)} texto(s) de aula com falha:", nivel="ERRO")
            for item in falhas:
                self.registrar(f"  {item}", nivel="ERRO")
        self.registrar("Download dos textos das aulas concluído!", nivel="SUCESSO")

    def ir_para_pagina_de_cursos(self, url_cursos: str = URL_CURSOS) -> None:
        """Deixa o navegador na página de cursos."""
        try:
            self.navegador.get(url_cursos)
            self.registrar("Navegador deixado na página de cursos")
        except Exception as e:
            self.registrar(
                "Não foi possível voltar à página de cursos", e, nivel="AVISO"
            )
