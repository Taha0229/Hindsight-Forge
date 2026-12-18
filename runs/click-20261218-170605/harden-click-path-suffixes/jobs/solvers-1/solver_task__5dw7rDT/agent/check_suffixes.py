import click, pytest
from click.testing import CliRunner
from pathlib import Path as P

@click.command()
@click.argument("f", type=click.Path(suffixes=[".tar.gz", ".txt"]))
def cmd(f): click.echo(f"ok:{f}")

r = CliRunner()
print(r.invoke(cmd, ["a.TAR.GZ"]).output)
print(r.invoke(cmd, ["a.gz"]).exit_code, r.invoke(cmd, ["a.gz"]).output)
print(r.invoke(cmd, [".txt"]).exit_code)
print(r.invoke(cmd, ["dir/.txt"]).exit_code)
print(r.invoke(cmd, ["x.TXT"]).output)
t = click.Path(suffixes=[".TXT", ".md"]).to_info_dict()
print(t["suffixes"], "suffixes" in click.Path().to_info_dict())
print(click.Path(suffixes=".txt").suffixes)
for bad in ([], "txt", ".", ""):
    try:
        click.Path(suffixes=bad); print("NO ERROR", bad)
    except ValueError as e: print("ValueError", bad)
p = click.Path(suffixes=".txt", exists=True)
print(p.convert("missing.txt", None, None) if False else "")
r2 = CliRunner().invoke(click.command()(lambda: None), [])
