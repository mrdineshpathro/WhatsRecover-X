from rich.panel import Panel


def banner(console):
    console.print(
        Panel(
            """[bold green][ WA-RECOVERX ]   >>>   Version: 1.1.0[/]
Advanced WhatsApp Recovery & Backup Analysis Toolkit
Developer: Dinesh Pathro   |   License: MIT
GitHub: https://github.com/mrdineshpathro
Instagram: https://www.instagram.com/mr_dineshpatro
Support: https://buymeacoffee.com/mrdineshpathro
[cyan]Authorized Device Recovery Only[/]""",
            border_style="green",
            expand=False,
        )
    )
