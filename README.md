# Livros Cruz — Sistema de Biblioteca

Sistema web em Python/Flask para organizar livros por nichos, controlar o estoque, registrar empréstimos e devoluções e identificar livros por ISBN.
- Painel com totais do acervo, disponíveis, emprestados e nichos.
- Cadastro manual ou identificação automática por ISBN usando a Open Library.
- Leitura de código de barras pela câmera, quando o navegador oferece `BarcodeDetector`.
- Organização por categoria e código físico do nicho.
- Controle de exemplares totais e disponíveis.
- Empréstimos com prazo configurável e baixa automática no estoque.
- Devolução com liberação automática do exemplar.
- Previsão de disponibilidade quando todos os exemplares estão emprestados.
- Busca e filtros do acervo.
- Banco SQLite criado automaticamente com dados de demonstração.
