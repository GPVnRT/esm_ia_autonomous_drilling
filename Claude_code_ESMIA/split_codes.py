"""Découpe une chaîne continue de codes en blocs de taille fixe (11 par défaut).

Usage :
    python split_codes.py "ABCDEFGHIJK12345678901..."      # chaîne en argument
    python split_codes.py -f codes.txt                     # chaîne lue dans un fichier
    echo "ABCDEFGHIJK..." | python split_codes.py          # chaîne via stdin
    python split_codes.py "..." -n 11 -o sortie.txt        # taille + fichier de sortie
"""

import argparse
import sys


def split_codes(s: str, size: int = 11) -> list[str]:
    s = "".join(s.split())  # retire espaces et retours à la ligne
    return [s[i:i + size] for i in range(0, len(s), size)]


def main() -> None:
    p = argparse.ArgumentParser(description="Sépare une chaîne continue en codes de taille fixe.")
    p.add_argument("chaine", nargs="?", help="Chaîne à découper (sinon -f ou stdin)")
    p.add_argument("-f", "--fichier", help="Fichier contenant la chaîne")
    p.add_argument("-n", "--taille", type=int, default=11, help="Longueur d'un code (défaut : 11)")
    p.add_argument("-o", "--sortie", help="Fichier de sortie (un code par ligne)")
    args = p.parse_args()

    if args.chaine:
        s = args.chaine
    elif args.fichier:
        with open(args.fichier, encoding="utf-8") as fh:
            s = fh.read()
    else:
        s = sys.stdin.read()

    codes = split_codes(s, args.taille)
    texte = "\n".join(codes)

    if args.sortie:
        with open(args.sortie, "w", encoding="utf-8") as fh:
            fh.write(texte + "\n")
    else:
        print(texte)

    msg = f"{len(codes)} codes"
    if codes and len(codes[-1]) != args.taille:
        msg += f" (attention : le dernier fait {len(codes[-1])} caractères)"
    print(msg, file=sys.stderr)


if __name__ == "__main__":
    main()
