"""ReCoup: a durable case manager that wins back refunds and billing errors for weeks."""


def main() -> None:
    from .cli import main as cli_main

    cli_main()
