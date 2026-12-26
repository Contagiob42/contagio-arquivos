# Arquivos do Contágio Launcher

Tudo em `site/` vai para o GitHub Pages. Os arquivos grandes de cada versão vão para as Releases.

A publicação só acontece se `ferramentas/verificar.py` aprovar assinaturas, campos e numeração.

## Criar as chaves (uma vez)

Use o [minisign](https://jedisct1.github.io/minisign/). A opção `-E` é obrigatória. Guarde os arquivos `.key` fora deste repositório.

```
minisign -G -E -p chaves/avisos.pub -s CAMINHO_SEGURO/avisos.key
minisign -G -E -p chaves/versoes.pub -s PENDRIVE/versoes.key
```

## Publicar uma notícia

1. Na primeira vez, copie `modelos/avisos.json` para `site/avisos.json` e troque os dados de exemplo.
2. Edite `site/avisos.json` e aumente `sequence` em 1.
3. Assine: `minisign -Sm site/avisos.json -s CAMINHO_SEGURO/avisos.key`
4. Confira: `python ferramentas/verificar.py`
5. Envie `avisos.json` e `avisos.json.minisig` juntos, no mesmo commit.

Depois de assinar, qualquer alteração exige assinar de novo.
