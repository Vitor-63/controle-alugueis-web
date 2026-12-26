# Guia de Execução com Docker e Deploy no Google Cloud Run

Este projeto continua funcionando normalmente com SQLite no desenvolvimento local (`manage.py runserver`). Os arquivos Docker abaixo preparam a mesma aplicação com **Gunicorn**, **WhiteNoise** e **PostgreSQL** para testes no **Docker Desktop** e publicação em nuvem.

> **Importante (fase de feedback):** mantenha o aviso de **dados fictícios** enquanto estiver coletando feedback de usuários externos. Nunca versione o arquivo `.env` nem chaves de API.

## 1. Testar localmente no Docker Desktop

1. Abra o **Docker Desktop** e aguarde o ícone ficar ativo.
2. No terminal, entre na pasta do projeto:
   ```powershell
   cd "c:\Codigos\Sistema de Controle de Aluguéis\controle_alugueis"
   ```
3. *(Opcional)* Copie `.env.example` para `.env` e troque as senhas de exemplo.
4. Suba o banco PostgreSQL e o servidor Gunicorn:
   ```powershell
   docker compose up --build
   ```
5. Acesse no navegador:
   - Aplicação: `http://127.0.0.1:8000`
   - Criar conta comum (para testar isolamento): `http://127.0.0.1:8000/cadastro/`
   - Painel administrativo: `http://127.0.0.1:8000/admin/`
6. Em outro terminal, crie um superusuário **dentro do banco PostgreSQL do container**:
   ```powershell
   docker compose exec web python manage.py createsuperuser
   ```
7. Para encerrar os contêineres (mantendo os dados no volume `pgdata`):
   ```powershell
   docker compose down
   ```

## 2. Publicar online no Google Cloud Run (quando estiver pronto)

O **Firebase Hosting** serve apenas arquivos estáticos e não executa Django diretamente. Para rodar o app no ecossistema Google:

1. Crie um banco **PostgreSQL** gerenciado (por exemplo, **Cloud SQL para PostgreSQL**, ou Neon/Supabase se quiser iniciar com custo zero para testes).
2. Configure as variáveis de ambiente (nunca em arquivo versionado; use Secret Manager ou as variáveis do serviço no Cloud Run):
   - `PRODUCAO=1`
   - `SECRET_KEY=<chave aleatória longa>`
   - `ALLOWED_HOSTS=<dominio-do-cloud-run>`
   - `CSRF_TRUSTED_ORIGINS=https://<dominio-do-cloud-run>`
   - `DATABASE_URL=postgres://<usuario>:<senha>@<host>:5432/<banco>`
   - `DB_SSL_REQUIRE=1` *(use `0` apenas se o conector Unix socket do Cloud SQL não exigir SSL)*
3. Faça o build e o deploy do contêiner com `gcloud run deploy` a partir da pasta `controle_alugueis/` (onde está o `Dockerfile`).
4. Depois do primeiro deploy, execute `createsuperuser` apontando para o banco de produção (via Cloud Run Job ou proxy do Cloud SQL).
5. *(Opcional)* Se quiser usar um domínio no **Firebase Hosting**, basta configurar um *rewrite* do `firebase.json` apontando para o serviço do Cloud Run.

## 3. Verificações antes de abrir para usuários externos

- `PRODUCAO=1` ativo (`DEBUG=False`).
- `SECRET_KEY` gerada exclusivamente para produção (nunca reutilize a chave local).
- `ALLOWED_HOSTS` e `CSRF_TRUSTED_ORIGINS` restritos apenas ao domínio real HTTPS.
- `django-axes` configurado para combinar `ip_address` e `username` atrás de proxy reverso.
- Migrações aplicadas e `manage.py check --deploy` sem erros críticos.
