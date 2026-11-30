# Deploy e configuração — Visualfil (Netlify + Apps Script)

Este guia cobre o deploy do protótipo Kanban na Netlify usando **Netlify Function** como proxy para o Google Apps Script, evitando expor tokens no frontend.

## 1) Estado do Git (antes de commitar)

Verifique o que será commitado:

```powershell
cd C:\Users\User\Downloads\Project-autofilter
git status
```

**Não commitar** (dados sensíveis/artefatos locais):
- `prototipo_netlify_kanban/dados.js`
- `prototipo_netlify_kanban/dados.json` (contêm dados reais)
- `__pycache__/`
- `.states/`
- `reflex.lock/` (a menos que o fluxo do projeto exija)
- `.env`, segredos, tokens

## 2) Commitar arquivos de código/configuração

Exemplo de commit seguro (ajuste conforme necessário):

```powershell
git add reflex_app/visualfil_reflex/dados.py `
        reflex_app/visualfil_reflex/tema.py `
        reflex_app/visualfil_reflex/visualfil_reflex.py `
        prototipo_netlify_kanban/index.html `
        prototipo_netlify_kanban/README.md `
        prototipo_netlify_kanban/netlify.toml `
        prototipo_netlify_kanban/netlify/functions/visualfil-api.mjs

git commit -m "Refaz Kanban de Confecção, corrige filtro por estoque e adiciona proxy Netlify"
git push
```

Se necessário, inclua também:
- `appscript/VisualfilCloud.gs` (se houve alterações no backend Apps Script)

## 3) Configurar variáveis de ambiente no Netlify

No Netlify: **Project configuration > Environment variables**.

Adicione (com escopo incluindo **Functions**):

| Variável | Valor | Observação |
|---|---|---|
| `APPS_SCRIPT_URL` | `https://script.google.com/macros/s/SEU_DEPLOY/exec` | URL do Web App do Apps Script |
| `APPS_SCRIPT_TOKEN` | `seu-token` | Token usado pelo Apps Script (NÃO injetado por padrão) |
| `APPS_SCRIPT_INJECT_SERVER_TOKEN` | `false` | Mantenha `false` em site público. Só `true` com acesso protegido (Netlify Access/SSO/senha). |

> Após alterar variáveis, faça **redeploy**.

## 4) Como a Function funciona

- Frontend chama: `/api/visualfil` (redirect para `/.netlify/functions/visualfil-api`).
- Arquivo: `prototipo_netlify_kanban/netlify/functions/visualfil-api.mjs`.
- A Function lê `APPS_SCRIPT_URL` e, opcionalmente, `APPS_SCRIPT_TOKEN`.
- Encaminha parâmetros permitidos: `action`, `demanda_id`, `demanda`, `callback`.
- Token do cliente (`?token=...`) é encaminhado para acesso por confecção.
- **Por padrão, não injeta `APPS_SCRIPT_TOKEN`**. Só injeta se `APPS_SCRIPT_INJECT_SERVER_TOKEN=true` e o endpoint/site estiver protegido.

Isso evita expor dados admin em um endpoint público.

## 5) Configurar Apps Script

1. Abra `appscript/VisualfilCloud.gs` no projeto Apps Script.
2. **Implantar > Gerenciar implantações > Editar > Nova versão**.
3. Configure Script Properties conforme o cenário:

   - `VF_READ_TOKEN`: token admin/leitura geral.
   - `VF_CONF_TOKENS_JSON`: tokens por confecção, ex.:

```json
{
  "tok_conf_abc123": "CONFECÇÃO A",
  "tok_conf_def456": { "confeccao": "CONFECÇÃO B", "ativo": true }
}
```

## 6) Deploy no Netlify

1. Publique a pasta `prototipo_netlify_kanban/`.
2. `netlify.toml` já define:
   - `publish = "."`
   - `functions = "netlify/functions"`
   - redirect `/api/visualfil`
3. Não é necessário build.

## 7) Testes pós-deploy

1. **Function/demandas**:
   - `https://SEU-SITE.netlify.app/api/visualfil?action=demandas`
   - Esperado: JSON com `ok: true` e lista de demandas (ou erro claro).

2. **Kanban por demanda**:
   - `https://SEU-SITE.netlify.app/api/visualfil?action=kanban&demanda_id=...`

3. **Token por confecção (frontend)**:
   - `https://SEU-SITE.netlify.app/?token=TOKEN_CONF`
   - Esperado: somente dados da confecção autorizada.

4. **Reflex**:
   - Login funciona e mostra overlay de carregamento.
   - Kanban de Confecção carrega pedidos filtrados por estoque vinculado (Saldo 2 negativo).
   - Ao filtrar confecção, Q.E. é recalculada.

## 8) Problemas comuns

- **`APPS_SCRIPT_URL não configurada`**: variável ausente no Netlify ou escopo sem Functions; corrigir e redeploy.
- **`Token de leitura obrigatório/inválido`**: conferir `APPS_SCRIPT_TOKEN`, `VF_READ_TOKEN`, `VF_CONF_TOKENS_JSON` e nova versão do deploy do Apps Script.
- **Dados vazios**: demanda sem agregado salvo (`agregado_salvar`/fluxo de carregamento).
- **Dados sensíveis públicos**: não publique `dados.js/dados.json` com dados reais sem controle de acesso. Prefira proxy + tokens.