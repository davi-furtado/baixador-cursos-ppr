import json
import queue
import sys
import threading
from pathlib import Path
from tkinter import filedialog, messagebox
from urllib.parse import urlsplit

import customtkinter as ctk

from scraper import (
    URL_CURSOS,
    URL_LOGIN,
    ColetorDeCursos,
    DownloadInterrompido,
    pasta_de_cursos,
)

NOME_APLICATIVO = "Baixador de Cursos PPR"
# Pasta usada em Downloads pelas versões anteriores
NOME_APLICATIVO_ANTIGO = "PPR Courses Downloader"

ARQUIVO_CONFIGURACOES = "configuracoes.json"
# Arquivo e chave das versões anteriores, lidos para não perder a pasta escolhida
ARQUIVO_CONFIGURACOES_ANTIGO = "settings.json"
CHAVE_PASTA = "pasta_destino"
CHAVE_PASTA_ANTIGA = "output_directory"

# Opções dos botões segmentados
BAIXAR_TUDO = "Tudo"
BAIXAR_TEXTOS = "Apenas textos"
CURSOS_CONTINUAR = "Continuar e pular"
CURSOS_SUBSTITUIR = "Substituir"


def pasta_do_aplicativo() -> Path:
    return (
        Path(sys.executable).resolve().parent
        if getattr(sys, "frozen", False)
        else Path(__file__).resolve().parent
    )


def pasta_de_destino_padrao() -> Path:
    existente = Path(pasta_de_cursos(str(pasta_do_aplicativo())))
    if existente.is_dir():
        return existente
    antiga = Path.home() / "Downloads" / NOME_APLICATIVO_ANTIGO
    nova = Path.home() / "Downloads" / NOME_APLICATIVO
    if not nova.is_dir() and antiga.is_dir():
        return antiga
    return nova


def normalizar_link_do_curso(link: str) -> str:
    partes_url = urlsplit(link.strip())
    if not partes_url.netloc:
        return ""
    return f"{partes_url.scheme.lower()}://{partes_url.netloc.lower()}{partes_url.path.rstrip('/')}"


def eh_link_de_curso(link: str) -> bool:
    partes_url = urlsplit(link)
    partes = [parte for parte in partes_url.path.split("/") if parte]
    return (
        partes_url.netloc in {"padrepauloricardo.org", "www.padrepauloricardo.org"}
        and len(partes) == 2
        and partes[0] == "cursos"
    )


class JanelaDeLogin(ctk.CTkToplevel):
    """Pede o e-mail e a senha; a resposta vai para `resposta`."""

    def __init__(self, janela_principal: ctk.CTk, resposta: queue.Queue) -> None:
        super().__init__(janela_principal)
        self.resposta = resposta
        self.respondido = False

        self.title("Entrar")
        self.geometry("360x250")
        self.resizable(False, False)
        self.grid_columnconfigure(0, weight=1)
        self.transient(janela_principal)
        self.protocol("WM_DELETE_WINDOW", self.cancelar)

        ctk.CTkLabel(
            self,
            text="Entrar",
            font=ctk.CTkFont(size=20, weight="bold"),
        ).grid(row=0, column=0, padx=24, pady=(20, 4), sticky="w")
        ctk.CTkLabel(
            self,
            text="A senha é usada apenas para entrar e não é salva.",
            wraplength=310,
            justify="left",
        ).grid(row=1, column=0, padx=24, pady=(0, 10), sticky="w")

        self.campo_email = ctk.CTkEntry(self, placeholder_text="E-mail")
        self.campo_email.grid(row=2, column=0, padx=24, pady=(0, 8), sticky="ew")
        self.campo_senha = ctk.CTkEntry(self, placeholder_text="Senha", show="•")
        self.campo_senha.grid(row=3, column=0, padx=24, pady=(0, 14), sticky="ew")
        self.campo_senha.bind("<Return>", lambda _evento: self.enviar())

        botoes = ctk.CTkFrame(self, fg_color="transparent")
        botoes.grid(row=4, column=0, padx=24, pady=(0, 16), sticky="ew")
        botoes.grid_columnconfigure((0, 1), weight=1)
        ctk.CTkButton(
            botoes,
            text="Cancelar",
            fg_color="transparent",
            border_width=1,
            command=self.cancelar,
        ).grid(row=0, column=0, padx=(0, 6), sticky="ew")
        ctk.CTkButton(botoes, text="Entrar", command=self.enviar).grid(
            row=0, column=1, padx=(6, 0), sticky="ew"
        )

        self.after(150, self.campo_email.focus)
        self.after(150, self.lift)

    def enviar(self) -> None:
        email = self.campo_email.get().strip()
        senha = self.campo_senha.get()
        if not email or not senha:
            return
        self.concluir((email, senha))

    def cancelar(self) -> None:
        self.concluir(None)

    def concluir(self, resultado: tuple[str, str] | None) -> None:
        if self.respondido:
            return
        self.respondido = True
        self.resposta.put(resultado)
        self.destroy()


class AplicativoBaixador(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        self.title(NOME_APLICATIVO)
        self.geometry("820x720")
        self.minsize(720, 640)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(8, weight=1)

        self.parada_pedida = threading.Event()
        self.eventos: queue.Queue[tuple[str, object]] = queue.Queue()
        self.coletor: ColetorDeCursos | None = None
        self.trabalhador: threading.Thread | None = None

        ctk.CTkLabel(
            self,
            text=NOME_APLICATIVO,
            font=ctk.CTkFont(size=24, weight="bold"),
        ).grid(row=0, column=0, padx=24, pady=(20, 12), sticky="w")

        ctk.CTkLabel(
            self,
            text="Links dos cursos (um por linha; deixe vazio para baixar todos):",
        ).grid(row=1, column=0, padx=24, sticky="w")
        fonte_mono = ctk.CTkFont(family="Consolas", size=13)
        self.caixa_links = ctk.CTkTextbox(self, height=120, font=fonte_mono)
        self.caixa_links.grid(row=2, column=0, padx=24, pady=(6, 14), sticky="nsew")

        opcoes = ctk.CTkFrame(self)
        opcoes.grid(row=3, column=0, padx=24, pady=(0, 14), sticky="ew")
        opcoes.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(opcoes, text="Baixar").grid(
            row=0, column=0, padx=12, pady=10, sticky="w"
        )
        self.var_modo = ctk.StringVar(value=BAIXAR_TUDO)
        ctk.CTkSegmentedButton(
            opcoes,
            values=[BAIXAR_TUDO, BAIXAR_TEXTOS],
            variable=self.var_modo,
        ).grid(row=0, column=1, padx=12, pady=10, sticky="ew")

        ctk.CTkLabel(opcoes, text="Cursos existentes").grid(
            row=1, column=0, padx=12, pady=(0, 10), sticky="w"
        )
        self.var_existentes = ctk.StringVar(value=CURSOS_CONTINUAR)
        ctk.CTkSegmentedButton(
            opcoes,
            values=[CURSOS_CONTINUAR, CURSOS_SUBSTITUIR],
            variable=self.var_existentes,
        ).grid(row=1, column=1, padx=12, pady=(0, 10), sticky="ew")

        destino = ctk.CTkFrame(self)
        destino.grid(row=4, column=0, padx=24, pady=(0, 14), sticky="ew")
        destino.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(destino, text="Salvar em").grid(row=0, column=0, padx=12, pady=10)
        self.var_destino = ctk.StringVar(value=self.carregar_pasta_salva())
        ctk.CTkEntry(destino, textvariable=self.var_destino).grid(
            row=0, column=1, padx=(0, 8), pady=10, sticky="ew"
        )
        ctk.CTkButton(
            destino, text="Escolher", width=90, command=self.escolher_pasta
        ).grid(row=0, column=2, padx=(0, 12), pady=10)

        acoes = ctk.CTkFrame(self)
        acoes.grid(row=5, column=0, padx=24, pady=(0, 10), sticky="ew")
        acoes.grid_columnconfigure(0, weight=1)

        self.botao_baixar = ctk.CTkButton(
            acoes,
            text="Iniciar downloads",
            height=42,
            command=self.iniciar_download,
        )
        self.botao_baixar.grid(row=0, column=0, padx=(12, 6), pady=12, sticky="ew")
        self.botao_parar = ctk.CTkButton(
            acoes,
            text="Parar",
            height=42,
            width=110,
            fg_color="transparent",
            border_width=1,
            state="disabled",
            command=self.parar_download,
        )
        self.botao_parar.grid(row=0, column=1, padx=(6, 12), pady=12)

        self.barra_progresso = ctk.CTkProgressBar(self)
        self.barra_progresso.grid(row=6, column=0, padx=24, pady=(0, 6), sticky="ew")
        self.barra_progresso.set(0)

        self.situacao = ctk.CTkLabel(self, text="Pronto", anchor="w")
        self.situacao.grid(row=7, column=0, padx=24, pady=(0, 6), sticky="ew")

        self.caixa_registro = ctk.CTkTextbox(self, height=170)
        self.caixa_registro.grid(row=8, column=0, padx=24, pady=(0, 20), sticky="nsew")
        self.caixa_registro.configure(state="disabled")

        self.protocol("WM_DELETE_WINDOW", self.fechar_aplicativo)
        self.verificar_eventos()

    # Configurações ------------------------------------------------------

    def arquivo_de_configuracoes(self) -> Path:
        return pasta_do_aplicativo() / ARQUIVO_CONFIGURACOES

    def carregar_pasta_salva(self) -> str:
        for nome_arquivo, chave in (
            (ARQUIVO_CONFIGURACOES, CHAVE_PASTA),
            (ARQUIVO_CONFIGURACOES_ANTIGO, CHAVE_PASTA_ANTIGA),
        ):
            try:
                caminho = pasta_do_aplicativo() / nome_arquivo
                dados = json.loads(caminho.read_text(encoding="utf-8"))
                salva = str(dados.get(chave, "")).strip()
                if salva:
                    return salva
            except OSError, ValueError:
                pass
        return str(pasta_de_destino_padrao())

    def salvar_pasta(self, pasta: Path) -> None:
        try:
            self.arquivo_de_configuracoes().write_text(
                json.dumps({CHAVE_PASTA: str(pasta)}), encoding="utf-8"
            )
        except OSError:
            pass  # não conseguir lembrar a pasta não causa problema

    def escolher_pasta(self) -> None:
        escolhida = filedialog.askdirectory(initialdir=self.var_destino.get())
        if escolhida:
            self.var_destino.set(escolhida)

    # Registro e eventos -------------------------------------------------

    def adicionar_ao_registro(self, mensagem: str) -> None:
        self.caixa_registro.configure(state="normal")
        self.caixa_registro.insert("end", mensagem.rstrip() + "\n")
        self.caixa_registro.see("end")
        self.caixa_registro.configure(state="disabled")

    def verificar_eventos(self) -> None:
        try:
            while True:
                evento, valor = self.eventos.get_nowait()
                if evento == "registro":
                    self.adicionar_ao_registro(str(valor))
                elif evento == "situacao":
                    self.situacao.configure(text=str(valor))
                elif evento == "progresso":
                    self.barra_progresso.set(float(valor))
                elif evento == "login":
                    JanelaDeLogin(self, valor)  # type: ignore[arg-type]
                elif evento == "concluido":
                    self.definir_ocupado(False)
        except queue.Empty:
            pass
        self.after(100, self.verificar_eventos)

    def definir_ocupado(self, ocupado: bool) -> None:
        self.botao_baixar.configure(
            state="disabled" if ocupado else "normal",
            text="Downloads em andamento..." if ocupado else "Iniciar downloads",
        )
        self.botao_parar.configure(state="normal" if ocupado else "disabled")

    # Ações --------------------------------------------------------------

    def ler_links(self) -> list[str] | None:
        """Links de cursos da caixa de texto (únicos); None se algum for inválido."""
        links: list[str] = []
        invalidos: list[str] = []
        for link_bruto in self.caixa_links.get("1.0", "end").splitlines():
            if not link_bruto.strip():
                continue
            link = normalizar_link_do_curso(link_bruto)
            if not link or not eh_link_de_curso(link):
                invalidos.append(link_bruto.strip())
            elif link not in links:
                links.append(link)
        if invalidos:
            self.adicionar_ao_registro(
                "Não é um link de curso (https://padrepauloricardo.org/cursos/...):"
            )
            for item in invalidos:
                self.adicionar_ao_registro(f"  {item}")
            return None
        return links

    def iniciar_download(self) -> None:
        links = self.ler_links()
        if links is None:
            return

        texto_destino = self.var_destino.get().strip()
        pasta_destino = (
            Path(texto_destino).expanduser()
            if texto_destino
            else pasta_de_destino_padrao()
        )
        try:
            pasta_destino.mkdir(parents=True, exist_ok=True)
        except OSError as erro:
            self.adicionar_ao_registro(
                f"Não foi possível criar a pasta de destino: {erro}"
            )
            return
        if (
            self.var_modo.get() == BAIXAR_TUDO
            and self.var_existentes.get() == CURSOS_SUBSTITUIR
        ):
            alvo = f"{len(links)} curso(s)" if links else "TODOS os cursos"
            if not messagebox.askyesno(
                "Substituir cursos existentes",
                f"As pastas existentes de {alvo} serão apagadas e baixadas novamente.\n\nContinuar?",
                icon="warning",
                default="no",
            ):
                return
        self.salvar_pasta(pasta_destino)

        self.parada_pedida.clear()
        self.caixa_registro.configure(state="normal")
        self.caixa_registro.delete("1.0", "end")
        self.caixa_registro.configure(state="disabled")
        self.barra_progresso.set(0)
        self.situacao.configure(text="Iniciando...")
        self.definir_ocupado(True)

        self.trabalhador = threading.Thread(
            target=self.executar_downloads,
            args=(
                links,
                pasta_destino,
                self.var_modo.get() == BAIXAR_TEXTOS,
                (
                    "substituir_todos"
                    if self.var_existentes.get() == CURSOS_SUBSTITUIR
                    else "continuar"
                ),
            ),
            daemon=True,
        )
        self.trabalhador.start()

    def parar_download(self) -> None:
        self.parada_pedida.set()
        self.botao_parar.configure(state="disabled")
        self.eventos.put(("situacao", "Parando após a etapa atual..."))

    def pedir_credenciais(self) -> tuple[str, str] | None:
        """Chamado pelo trabalhador: mostra a janela de login e espera a resposta."""
        resposta: queue.Queue[tuple[str, str] | None] = queue.Queue()
        self.eventos.put(("login", resposta))
        return resposta.get()

    def executar_downloads(
        self,
        links: list[str],
        pasta_destino: Path,
        apenas_textos: bool,
        politica: str,
    ) -> None:

        def registrar(mensagem: str) -> None:
            self.eventos.put(("registro", mensagem))

        def progredir(fracao: float, mensagem: str) -> None:
            self.eventos.put(("progresso", fracao))
            self.eventos.put(("situacao", mensagem))

        try:
            self.eventos.put(("situacao", "Abrindo o navegador..."))
            self.coletor = ColetorDeCursos(
                pasta_base=str(pasta_destino),
                arquivo_cookies=str(pasta_do_aplicativo() / "cookies.json"),
                ao_registrar=registrar,
                ao_progredir=progredir,
                fornecer_credenciais=self.pedir_credenciais,
                evento_parar=self.parada_pedida,
                manter_navegador_aberto=False,
                modo_depuracao=False,
            )
            self.coletor.verificar_parada()
            self.eventos.put(("situacao", "Entrando..."))
            self.coletor.entrar(URL_LOGIN)

            if apenas_textos:
                self.coletor.baixar_apenas_textos(
                    URL_CURSOS, urls_escolhidas=links or None
                )
            else:
                self.coletor.baixar_todos_os_cursos(
                    URL_CURSOS, politica=politica, urls_escolhidas=links or None
                )

            self.eventos.put(("progresso", 1.0))
            self.eventos.put(("situacao", "Todos os downloads concluídos"))
            self.eventos.put(("registro", "Downloads concluídos."))
        except DownloadInterrompido as interrupcao:
            self.eventos.put(("situacao", "Interrompido"))
            self.eventos.put(("registro", f"Interrompido: {interrupcao}"))
        except Exception as erro:
            self.eventos.put(("situacao", "Falhou"))
            self.eventos.put(("registro", f"Erro: {erro}"))
            self.eventos.put(("registro", "Confira os erros acima e tente novamente."))
        finally:
            if self.coletor:
                self.coletor.fechar()
                self.coletor = None
            self.eventos.put(("concluido", ""))

    def fechar_aplicativo(self) -> None:
        self.parada_pedida.set()
        self.finalizar_fechamento()

    def finalizar_fechamento(self, tentativas: int = 0) -> None:
        coletor = self.coletor
        if coletor:
            coletor.fechar()
        elif self.trabalhador and self.trabalhador.is_alive() and tentativas < 300:
            # o navegador ainda está abrindo: espera para poder fechá-lo
            self.after(100, lambda: self.finalizar_fechamento(tentativas + 1))
            return
        self.destroy()


if __name__ == "__main__":
    aplicativo = AplicativoBaixador()
    if "--autoteste" in sys.argv:
        # Monta a janela e a fecha: verifica se o programa inicia
        aplicativo.after(1200, aplicativo.destroy)
    aplicativo.mainloop()
