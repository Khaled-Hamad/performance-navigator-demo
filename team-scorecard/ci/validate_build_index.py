import sys

SUPPORTED = {"https://pypi.org/simple/", "https://pypi.tuna.tsinghua.edu.cn/simple/"}


def validate(index: str) -> None:
    if index not in SUPPORTED:
        raise ValueError("Use a supported public HTTPS package index without credentials or URL parameters.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Supply one supported public HTTPS package index.")
    try:
        validate(sys.argv[1])
    except ValueError as error:
        raise SystemExit(str(error)) from None
