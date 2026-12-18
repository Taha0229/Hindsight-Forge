import click
from click.testing import CliRunner

@click.command()
@click.password_option(min_length=8)
def cmd(password):
    click.echo(f"ok {password}")

@click.command()
@click.password_option(prompt=False, min_length=3)
def cmd2(password):
    click.echo(f"got {password!r}")

r = CliRunner()
res = r.invoke(cmd, input="short\nlongenough\nlongenough\n")
print(res.exit_code, repr(res.output))
res = r.invoke(cmd, input="short\n")
print(res.exit_code, repr(res.output))
res = r.invoke(cmd2, [])
print(res.exit_code, repr(res.output))
res = r.invoke(cmd2, ["--password", "ab"])
print(res.exit_code, repr(res.output))
for bad in (0, -1, True, "8"):
    try:
        click.password_option(min_length=bad); print("no error", bad)
    except ValueError as e: print("VE", e)
