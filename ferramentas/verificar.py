"""Confere os JSON de site/ antes de publicar. Uso: python ferramentas/verificar.py [raiz do repositorio]

Requer: pip install cryptography
Um JSON ausente nao e erro; um JSON presente precisa estar assinado e valido.
"""
import base64
import datetime
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

CHAVES = {"avisos.json": "avisos.pub", "producao.json": "versoes.pub", "teste.json": "versoes.pub"}
LIMITE_JSON = 1024 * 1024
LIMITE_ARQUIVO = 512 * 1024 * 1024
LIMITE_TOTAL = 2 * 1024 * 1024 * 1024
RESERVADOS = re.compile(r"(?i)^(con|prn|aux|nul|com[1-9]|lpt[1-9])(\.|$)")


class Erro(Exception):
    pass


def exigir(condicao, mensagem):
    if not condicao:
        raise Erro(mensagem)


def inteiro(valor):
    return isinstance(valor, int) and not isinstance(valor, bool) and valor >= 0


def texto(valor):
    return isinstance(valor, str) and bool(valor.strip())


def https(valor):
    return isinstance(valor, str) and valor.startswith("https://")


def data_utc(valor):
    try:
        return datetime.datetime.strptime(valor, "%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError):
        raise Erro(f"data invalida: {valor!r} (use 2027-01-10T21:00:00Z)") from None


def sem_repetidos(pares):
    nomes = [nome for nome, _ in pares]
    exigir(len(nomes) == len(set(nomes)), "campo repetido no JSON")
    return dict(pares)


def verificar_assinatura(dados, assinatura, publica):
    try:
        chave = base64.b64decode(publica.split("\n")[1], validate=True)
        linhas = assinatura.replace("\r", "").split("\n")
        bloco = base64.b64decode(linhas[1], validate=True)
        geral = base64.b64decode(linhas[3], validate=True)
        exigir(linhas[2].startswith("trusted comment: "), "assinatura sem comentario confiavel")
        comentario = linhas[2][len("trusted comment: "):].encode()
        exigir(len(chave) == 42 and chave[:2] == b"Ed", "a chave publica nao e Ed25519 (crie com minisign -G -E)")
        exigir(len(bloco) == 74 and bloco[:2] == b"ED", "a assinatura nao esta no formato esperado")
        exigir(bloco[2:10] == chave[2:10], "assinado com outra chave")
        ed = Ed25519PublicKey.from_public_bytes(chave[10:])
        ed.verify(bloco[10:], hashlib.blake2b(dados).digest())
        ed.verify(geral, bloco[10:] + comentario)
    except (IndexError, ValueError):
        raise Erro("arquivo de assinatura ou chave ilegivel") from None
    except InvalidSignature:
        raise Erro("a assinatura nao confere: assine de novo depois de editar") from None


def verificar_avisos(j):
    manutencao = j["maintenance"]
    exigir(isinstance(manutencao["active"], bool), "maintenance.active deve ser true ou false")
    inicio, fim = manutencao["startsAt"], manutencao["endsAt"]
    exigir((inicio is None) == (fim is None), "manutencao precisa de inicio e fim, ou nenhum")
    if inicio is not None:
        exigir(data_utc(inicio) < data_utc(fim), "a manutencao termina antes de comecar")
    exigir(isinstance(manutencao["message"], str), "maintenance.message deve ser texto")
    servidor = j["server"]
    exigir(texto(servidor["name"]) and texto(servidor["host"]), "server precisa de name e host")
    exigir(inteiro(servidor["queryPort"]) and 1 <= servidor["queryPort"] <= 65535, "queryPort invalida")
    exigir(len(j["news"]) <= 20, "no maximo 20 noticias")
    ids = [n["id"] for n in j["news"]]
    exigir(len(ids) == len(set(ids)), "id de noticia repetido")
    for n in j["news"]:
        exigir(texto(n["id"]) and texto(n["title"]) and texto(n["body"]), "noticia sem id, titulo ou texto")
        exigir(isinstance(n["pinned"], bool), "pinned deve ser true ou false")
        data_utc(n["publishedAt"])
        for campo in ("imageUrl", "linkUrl"):
            exigir(n[campo] is None or https(n[campo]), f"{campo} deve usar https://")


def verificar_manifesto(j, canal):
    exigir(j["channel"] == canal, f"channel deveria ser {canal}")
    for campo in ("releaseId", "minLauncherVersion", "gameBuild", "steamBranch"):
        exigir(texto(j[campo]), f"{campo} vazio")
    exigir(j["rollbackOf"] is None or texto(j["rollbackOf"]), "rollbackOf invalido")
    exigir(isinstance(j["changelog"], list) and all(isinstance(t, str) for t in j["changelog"]), "changelog invalido")
    for item in j["workshopItems"]:
        exigir(re.fullmatch(r"\d+", item["id"]) and texto(item["title"]), "item da Workshop invalido")
        exigir(isinstance(item["required"], bool), "required deve ser true ou false")
    exigir(len(j["files"]) <= 2000, "mais de 2.000 arquivos")
    vistos, total = set(), 0
    for f in j["files"]:
        exigir(f["root"] == "profile", "root deve ser profile")
        for parte in f["path"].split("/"):
            valido = re.fullmatch(r"[A-Za-z0-9._-]+", parte) and not parte.endswith(".") and not RESERVADOS.match(parte)
            exigir(valido, f"caminho recusado: {f['path']}")
        exigir(f["path"].lower() not in vistos, f"caminho repetido: {f['path']}")
        vistos.add(f["path"].lower())
        exigir(inteiro(f["size"]) and f["size"] <= LIMITE_ARQUIVO, f"tamanho invalido: {f['path']}")
        total += f["size"]
        exigir(re.fullmatch(r"[0-9a-f]{64}", f["sha256"]), f"sha256 invalido: {f['path']}")
        exigir(1 <= len(f["urls"]) <= 3 and all(https(u) for u in f["urls"]), f"urls invalidas: {f['path']}")
    exigir(total <= LIMITE_TOTAL, "versao maior que 2 GiB")


def verificar_historico(raiz, nome, dados, sequencia):
    """Recusa numero repetido ou menor que qualquer um ja registrado no Git."""
    def git(*args):
        return subprocess.run(["git", "-C", str(raiz), *args], capture_output=True, check=False)

    if git("rev-parse", "HEAD").returncode != 0:
        return
    caminho = f"site/{nome}"
    for commit in git("log", "--format=%H", "--", caminho).stdout.decode().split():
        antigo = git("show", f"{commit}:{caminho}")
        if antigo.returncode != 0 or antigo.stdout == dados:
            continue
        try:
            anterior = json.loads(antigo.stdout)["sequence"]
        except (ValueError, KeyError, TypeError):
            continue
        exigir(sequencia > anterior, f"sequence deve ser maior que {anterior}")


def verificar_json(raiz, nome):
    dados = (raiz / "site" / nome).read_bytes()
    exigir(len(dados) <= LIMITE_JSON, "maior que 1 MiB")
    assinatura = raiz / "site" / f"{nome}.minisig"
    publica = raiz / "chaves" / CHAVES[nome]
    exigir(assinatura.exists(), f"falta {assinatura.name}")
    exigir(publica.exists(), f"falta chaves/{publica.name}")
    verificar_assinatura(dados, assinatura.read_text(encoding="utf-8"), publica.read_text(encoding="utf-8"))
    try:
        j = json.loads(dados, object_pairs_hook=sem_repetidos)
        exigir(j["schemaVersion"] == 1, "schemaVersion deve ser 1")
        exigir(inteiro(j["sequence"]), "sequence deve ser um numero inteiro")
        data_utc(j["publishedAt"])
        if nome == "avisos.json":
            verificar_avisos(j)
        else:
            verificar_manifesto(j, nome.removesuffix(".json"))
    except KeyError as erro:
        raise Erro(f"falta o campo {erro}") from None
    except (TypeError, AttributeError):
        raise Erro("um campo tem o tipo errado") from None
    except ValueError as erro:
        raise Erro(f"JSON invalido: {erro}") from None
    verificar_historico(raiz, nome, dados, j["sequence"])


def main():
    raiz = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    falhou = False
    for arquivo in sorted((raiz / "site").glob("*.json")):
        try:
            exigir(arquivo.name in CHAVES, "nome de arquivo desconhecido")
            verificar_json(raiz, arquivo.name)
            print(f"ok    {arquivo.name}")
        except Erro as erro:
            falhou = True
            print(f"ERRO  {arquivo.name}: {erro}")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
