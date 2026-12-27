from coletor import URL_CURSOS, URL_LOGIN, ColetorDeCursos
from sys import argv


def main() -> None:
    if not (
        (len(argv) == 2 and argv[1] in ("--todos-os-cursos", "--apenas-textos"))
        or (len(argv) == 3 and argv[1] == "--curso")
    ):
        print(
            """-> Use um dos comandos abaixo:\n>>> principal.py --todos-os-cursos\n>>> principal.py --apenas-textos\n>>> principal.py --curso [link do curso]"""
        )
        return

    coletor = ColetorDeCursos()
    coletor.entrar(URL_LOGIN)

    try:
        if argv[1] == "--todos-os-cursos":
            coletor.baixar_todos_os_cursos(URL_CURSOS)
        elif argv[1] == "--apenas-textos":
            coletor.baixar_apenas_textos(URL_CURSOS)
        else:
            coletor.baixar_curso(argv[2])
    finally:
        coletor.ir_para_pagina_de_cursos(URL_CURSOS)


if __name__ == "__main__":
    main()
