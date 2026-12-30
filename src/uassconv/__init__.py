import sys

def log_error(message: str) -> None:
    print(f"\033[31m[err]: {message}\033[0m", file=sys.stderr)

def log_warning(message: str) -> None:
    print(f"\033[33m[wrn]: {message}\033[0m", file=sys.stderr)
