import os, tempfile
from click.testing import CliRunner
import click
from click.types import Path as P

def run(t, args):
    @click.command()
    @click.argument("f", type=t)
    def cmd(f): click.echo(f"OK:{f}")
    r = CliRunner().invoke(cmd, args)
    return r.exit_code, r.output.strip()

t = P(suffixes=".txt")
print(run(t, ["x.txt"]))
print(run(t, ["X.TXT"]))
print(run(t, [".txt"]))
print(run(t, ["dir/.txt"]))
print(run(t, ["x.md"]))
print(run(P(suffixes=[".tar.gz", ".txt"]), ["a.tar.gz"]))
print(run(P(suffixes=[".tar.gz", ".txt"]), ["a.gz"]))
print(run(P(exists=True, suffixes=".txt"), ["nope.txt"]))
print(run(P(exists=True, suffixes=".txt"), ["nope.md"]))
print(run(P(allow_dash=True, suffixes=".txt"), ["-"]))
for bad in ([], "txt", ".", ["ok.txt", "bad"]):
    try:
        P(suffixes=bad); print("NO ERROR", bad)
    except ValueError as e: print("ValueError", bad, e)
print(P(suffixes=[".TXT", ".md"]).to_info_dict()["suffixes"], "suffixes" in P().to_info_dict())
