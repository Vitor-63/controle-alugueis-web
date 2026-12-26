# Sistema de Controle de Aluguéis

Aplicação web em Django para controle simples e privado de imóveis, inquilinos, contratos, cobranças, pagamentos e estornos.

> **Aviso de ambiente de testes:** utilize apenas **dados fictícios** enquanto estiver testando localmente ou coletando feedback externo.

## Principais funcionalidades

- **Contas isoladas por proprietário:** cada usuário cadastrado em `/cadastro/` tem acesso somente aos próprios imóveis, pessoas, contratos, cobranças e pagamentos (sem acesso ao `/admin/`).
- **CPF e nome validados:** CPF aceito com ou sem pontuação, salvo com 11 dígitos (único por conta) e exibido como `000.000.000-00`; nome aceita apenas letras com acentos, espaço, hífen e apóstrofo.
- **Vencimento inteligente (1 a 31):** meses mais curtos (inclusive fevereiro comum e bissexto) usam automaticamente o último dia válido.
- **Multa e juros transparentes:** multa única sobre o valor vencido, juros simples pro-rata dia a dia (mês de 30 dias) até a data de cada pagamento, e recálculo automático em estornos (LIFO).
- **Histórico imutável:** pagamentos não podem ser editados nem apagados; estornos são registrados via seletor explícito com confirmação.
- **Índice de reajuste e encargos configuráveis:** `IPCA`, `IGP-M`, `INPC`, `IVAR` e `Sem reajuste`; tetos de multa/juros configuráveis por ambiente (`MULTA_MAX_PCT`, `JUROS_MES_MAX_PCT`).
- **Modo claro e modo escuro:** alternador no topo (também em `/entrar/` e `/cadastro/`), respeitando inicialmente a preferência do sistema operacional e salvando a escolha no navegador.
- **Feedback integrado:** rota `/feedback/` para usuários logados (consulta somente leitura no `/admin/`).
- **Healthcheck:** rota pública `/health/` retornando `{"status": "ok"}`.

## Estrutura principal

```text
controle_alugueis/
├── alugueis/
│   ├── forms.py          # Formulários localizados (pt-br) e isolamento por conta
│   ├── ia.py             # Dados anônimos isolados por proprietário (resumo opcional)
│   ├── models.py         # Imovel, Pessoa, Contrato, Cobranca, Pagamento, Feedback
│   ├── services.py       # Geração de cobranças e cálculo de atraso/estornos
│   ├── static/alugueis/  # styles.css (claro/escuro) e theme.js
│   ├── templates/        # Telas da Variante C, login, cadastro e formulários
│   ├── validators.py     # Validações de CPF, nome, multa e juros
│   └── views.py          # Fluxo web autenticado + /health/
├── config/
│   ├── settings.py       # SQLite local ou DATABASE_URL (PostgreSQL) em nuvem
│   └── urls.py
├── Dockerfile
├── docker-compose.yml
├── entrypoint.sh
├── .env.example
├── DEPLOY.md             # Guia Docker Desktop e Google Cloud Run
└── requirements.txt
```

## Como executar localmente (Python + SQLite)

```powershell
cd "c:\Codigos\Sistema de Controle de Aluguéis\controle_alugueis"
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Acesse:
- Aplicação: `http://127.0.0.1:8000`
- Criar conta comum: `http://127.0.0.1:8000/cadastro/`
- Painel administrativo: `http://127.0.0.1:8000/admin/`
- Healthcheck: `http://127.0.0.1:8000/health/`

## Como executar os testes

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test alugueis --pattern=test*.py
```

## Como executar com Docker Desktop e publicar

Consulte [DEPLOY.md](DEPLOY.md).

## Variáveis de ambiente principais

Veja o modelo completo sem segredos em [.env.example](.env.example):
- `PRODUCAO`: `1` ativa modo produção (`DEBUG=False`, HTTPS, `WhiteNoise` manifest).
- `SECRET_KEY`: chave aleatória exclusiva de produção.
- `ALLOWED_HOSTS` e `CSRF_TRUSTED_ORIGINS`: domínios autorizados.
- `DATABASE_URL` e `DB_SSL_REQUIRE`: conexão PostgreSQL (quando ausente, usa SQLite).
- `MULTA_MAX_PCT` (padrão `10`) e `JUROS_MES_MAX_PCT` (padrão `1`).
- `AXES_IPWARE_PROXY_COUNT`: número de proxies reversos confiáveis à frente da aplicação.
