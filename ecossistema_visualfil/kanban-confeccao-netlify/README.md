# Sistema 3 — Kanban de Prioridades na Netlify + Admin

Visualização da confecção com **demanda escolhida pelo analista**, mais uma página de
controle administrativo super robusta.

> **Guia prático de utilização (analistas e confecções): [`GUIA_USO.md`](GUIA_USO.md).**

## Páginas

- `index.html` — quadro por prioridade, KPIs, filtros, tabela, detalhe, CSV, token por
  confecção, auto-refresh e fallback local (`dados_demo.json`).
- `admin.html` — painel administrativo com:
  - login por senha do servidor, cookie assinado HttpOnly/SameSite/Secure, CSRF;
  - rate limit (5 tentativas / 15 min) e bloqueio temporário por IP;
  - visão geral com saúde do barramento e publicação ativa;
  - **publicação por demanda e por confecção** (`todas`, `selecionadas`, `nenhuma`),
    notas, ativar/desativar e sincronização imediata do Kanban;
  - lista de demandas, gestão de tokens de leitura, eventos do Kanban e auditoria completa;
  - histórico de publicações com ator, ação, alvo e detalhe.

## Functions

| Function | Rota | Finalidade |
|---|---|---|
| `visualfil-api.mjs` | `/api/visualfil` | GET de `demandas`, `kanban`, `publicacao`; nunca injeta token admin por padrão. |
| `admin-api.mjs` | `/api/admin-api` | POST autenticado; proxy das actions do barramento e auditoria de cada escrita. |

Actions aceitas pelo admin: `demandas`, `agregado`, `publicacao_ler`, `publicacao_salvar`,
`publicacao_historico`, `auditoria_listar`, `eventos_listar`, `barramento_saude`,
`sincronizar_kanban`, `tokens_web_listar`, `token_web_salvar`, `token_web_excluir`.

## Deploy

1. Publique esta pasta na Netlify (sem build; `netlify.toml` já traz os redirects).
2. Configure apenas `APPS_SCRIPT_URL`, `APPS_SCRIPT_TOKEN`, `VF_ADMIN_TOKEN`,
   `ADMIN_PASSWORD`, `ADMIN_SESSION_SECRET` e `VF_ADMIN_SENHA`.
   **Não** defina `ADMIN_USER`, `VF_ADMIN_USER` nem `APPS_SCRIPT_INJECT_SERVER_TOKEN`:
   os padrões do código (`admin`, `admin`, `false`) já bastam, e valores curtos como
   esses fazem o scanner de segredos do Netlify falhar o build por aparecerem no site.
3. Redeploy com **Clear cache and deploy site**.
4. Teste: `/api/visualfil?action=demandas` e login em `/admin.html`.

## Validação local

```powershell
node dev_server.mjs
python ..\_shared\testes\validar_admin_api.py
```

Abra `http://localhost:8513` e `http://localhost:8513/admin.html` (senha `admin`).

> Em demo, as alterações do admin vivem apenas na memória da function; em produção,
> toda publicação/token é gravada no Apps Script e auditada na aba `AUDITORIA`.
