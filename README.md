# Livros Cruz — Sistema de Biblioteca

Sistema web em Python/Flask para organizar livros por nichos, controlar o estoque, registrar empréstimos e devoluções e identificar livros por ISBN.

## Recursos

- Painel com totais do acervo, disponíveis, emprestados e nichos.
- Cadastro manual ou identificação automática por ISBN usando a Open Library.
- Leitura de código de barras pela câmera, quando o navegador oferece `BarcodeDetector`.
- Organização por categoria e código físico do nicho.
- Controle de exemplares totais e disponíveis.
- Empréstimos com prazo configurável e baixa automática no estoque.
- Devolução com liberação automática do exemplar.
- Previsão de disponibilidade quando todos os exemplares estão emprestados.
- Busca e filtros do acervo.
- Cadastro de clientes com nome, celular e observações.
- Busca de cliente por nome ou número de celular, com prevenção de duplicidade.
- Ficha individual com livros atuais, histórico, retirada, previsão e devolução.
- Locação diretamente após consultar um livro, usando cliente existente ou criando um novo.
- Calendário visual de disponibilidade com os dias ocupados e as devoluções previstas.
- Banco SQLite criado automaticamente com dados de demonstração.

## Abrir no PyCharm

1. Extraia o arquivo ZIP.
2. No PyCharm, escolha **Open** e selecione a pasta `livros_cruz_flask`.
3. Abra o Terminal do PyCharm e crie o ambiente virtual:

   **Windows (PowerShell):**

   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

   **macOS/Linux:**

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

4. Execute `app.py` pelo botão verde do PyCharm ou pelo terminal:

   ```bash
   python app.py
   ```

5. Abra `http://127.0.0.1:5000` no navegador.

## Leitura pela câmera

O acesso à câmera exige permissão do navegador e funciona em `localhost` ou em uma página HTTPS. Caso o navegador não suporte leitura nativa de código de barras, digite o ISBN no campo manual. A identificação automática consulta a Open Library; por isso, precisa de internet.

## Banco de dados

O arquivo `instance/livros_cruz.db` é criado na primeira execução. Para começar com um banco novo, feche o sistema e exclua apenas esse arquivo. Na próxima execução, o banco e os dados de demonstração serão recriados.

Ao abrir esta versão sobre um banco criado anteriormente, a tabela de clientes e os vínculos com o histórico são adicionados automaticamente. Os empréstimos antigos são preservados e associados aos clientes encontrados pelos dados já registrados.

## Publicar no Render

O projeto inclui `render.yaml` e Gunicorn, ficando pronto para implantação como **Web Service**.

1. Coloque os arquivos deste projeto em um repositório do GitHub.
2. No painel do Render, selecione **New > Blueprint**.
3. Conecte o repositório do GitHub.
4. O Render encontrará o arquivo `render.yaml`. Confirme a criação do serviço.
5. Aguarde o estado **Live** e abra a URL terminada em `.onrender.com`.

Para atualizar um serviço já publicado, substitua os arquivos do repositório no GitHub e confirme o commit. O Render iniciará uma nova publicação automaticamente.

Se preferir criar um **Web Service** manualmente, utilize:

- Language: `Python 3`
- Build Command: `pip install -r requirements.txt`
- Start Command: `gunicorn app:app`
- Health Check Path: `/health`

### Importante sobre o banco no plano gratuito

No plano gratuito, o sistema abre e funciona publicamente, mas o armazenamento local é temporário. Cadastros, empréstimos e alterações no SQLite podem ser apagados quando o serviço reiniciar ou for publicado novamente.

Para uso real e permanente, escolha uma destas opções:

- Serviço pago com **Persistent Disk** montado em `/var/data` e variável `DATABASE_PATH=/var/data/livros_cruz.db`.
- Migração do banco para PostgreSQL.
