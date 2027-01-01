# Tutoriais do Contágio Launcher

Tudo neste ramo aparece na aba **Tutoriais Contágio** do launcher, em até uns 10 minutos.

## Adicionar um tutorial

1. Crie no seu PC uma pasta com o id do tutorial, como `agua-potavel`. Use só letras minúsculas sem acento, números e hífen.
2. Ponha nela a capa e as imagens, em .png, .jpg ou .webp. As imagens têm 1080 px de largura. A capa fica melhor em 1080 x 608.
3. Aqui, clique em **Add file > Upload files**, arraste a pasta e salve em **Commit changes**.
4. Abra `tutoriais.json`, clique no lápis, copie um bloco inteiro, de `{` até `}`, e cole depois do último. Separe os dois com uma vírgula.
5. Troque `id`, `titulo`, `descricao`, `capa`, `imagens` (na ordem das partes) e `posicao`, e salve.

Os nomes das imagens precisam ser iguais aos dos arquivos, com as mesmas maiúsculas. Se um item tiver erro, só ele fica de fora. Se o arquivo todo tiver erro, os jogadores continuam vendo a última lista boa.
