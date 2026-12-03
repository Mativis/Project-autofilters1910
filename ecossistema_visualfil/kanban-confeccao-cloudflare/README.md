# Kanban de Prioridades — Cloudflare Pages

Versão do **Kanban de Prioridades** preparada para deploy na **Cloudflare Pages**,
sem build e sem dependências de runtime Node.

Mantém o mesmo contrato do ecossistema Visualfil:

- `index.html` + `app.js` + `contrato.js` — quadro público por prioridade.
- `admin.html` + `admin.js` — painel administrativo (login, publicação, tokens, eventos e auditoria).
- `functions/api/visualfil.js` — gateway público de leitura para o Apps Script.
- `functions/api/admin-api.js` — painel/API administrativa com sessão assinada, CSRF e auditoria.
- `dados_demo.json` — fallback local quando o backend não está configurado.

O backend continua sendo o **Visualfil Cloud (Apps Script)**. Nenhum segredo fica no navegador.

> **Atenção:** este projeto usa `functions/` (Pages Functions). O uploader de assets do
> painel (drag-and-drop) e o fluxo de **Workers** não compilam essa pasta. Use
> **Git integration** ou **`npx wrangler pages deploy .`**. O comando `wrangler deploy`
> é para Workers e **não** publica este projeto como Pages.

---

## 1. Estrutura

```text
kanban-confeccao-cloudflare/
├── index.html
├── admin.html
├── app.js
├── admin.js
├── contrato.js
├── styles.css
├── dados_demo.json
├── robots.txt
├── _headers
├── _routes.json
├── wrangler.toml
├── package.json
├── .dev.vars.example
└── functions/
    └── api/
        ├── visualfil.js    → /api/visualfil
        └── admin-api.js    → /api/admin-api
```

As rotas são definidas pelo caminho dos arquivos dentro de `functions/`:

| Arquivo | Rota |
|---|---|
| `functions/api/visualfil.js` | `/api/visualfil` |
| `functions/api/admin-api.js` | `/api/admin-api` |

`_routes.json` limita a execução das Functions a `/api/*`. Todo o restante é servido
como arquivo estático pela CDN da Cloudflare.

---

## 2. Deploy pela integração Git (recomendado)

1. Suba esta pasta no GitHub (o repositório do projeto já contém).
2. No painel da Cloudflare: **Workers & Pages → Create → Pages → Connect to Git**.
3. Selecione o repositório.
4. Configure o projeto:

| Campo | Valor |
|---|---|
| Production branch | `main` |
| Framework preset | `None` |
| Build command | *(vazio)* |
| Build output directory | `.` |
| Root directory | `ecossistema_visualfil/kanban-confeccao-cloudflare` |

> O diretório raiz precisa apontar para esta pasta porque `functions/` e os arquivos
> estáticos estão juntos. Com build vazio e saída `.`, a Cloudflare publica os arquivos
> e monta as Functions automaticamente.

5. Em **Settings → Variables and Secrets**, cadastre as variáveis da seção 3
   para **Production** e **Preview**.
6. Clique em **Save and Deploy**.

A cada push na branch de produção a Cloudflare refaz o deploy. Pull requests ganham
uma URL de preview isolada.

> `wrangler.toml` usa o nome `visualfil-kanban`. Se o projeto for criado com outro nome,
> ajuste o campo `name` do arquivo (ou remova o arquivo e use apenas a configuração do
> painel). O diretório de saída continua sendo `.`.

---

## 3. Variáveis de ambiente

| Variável | Obrigatória | Descrição |
|---|---|---|
| `APPS_SCRIPT_URL` | Sim (produção) | URL `/exec` da Web App do Visualfil Cloud. |
| `APPS_SCRIPT_TOKEN` | Sim | Token de **leitura** (`VF_READ_TOKEN`). Injetado no servidor. |
| `VF_ADMIN_TOKEN` | Sim | Token administrativo do barramento (`VF_ADMIN_TOKEN` do Cloud). |
| `ADMIN_PASSWORD` | Sim | Senha do painel Admin. Sem ela, o app entra em modo demo. |
| `ADMIN_SESSION_SECRET` | Recomendada | Segredo separado para assinar o cookie de sessão. |
| `ADMIN_USER` | Opcional | Nome exibido na sessão (padrão: `admin`). |

Sem `APPS_SCRIPT_URL`, o site funciona em **modo demo** com `dados_demo.json` e a senha
`admin`. Isso serve apenas para validação visual.

> A Cloudflare trata variáveis como secrets quando cadastradas em **Variables and Secrets**.
> Nunca coloque tokens em `app.js`, `admin.js` ou no HTML.

---

## 4. Deploy direto com Wrangler (alternativa)

Requer Node.js instalado.

```powershell
cd ecossistema_visualfil/kanban-confeccao-cloudflare
npx wrangler@latest pages deploy . --project-name=visualfil-kanban
```

Na primeira execução o Wrangler cria o projeto e abre o login da Cloudflare.
As variáveis de produção devem ser cadastradas no painel (ou via `wrangler pages secret put`).

---

## 5. Desenvolvimento local

1. Copie `.dev.vars.example` para `.dev.vars` e preencha.
2. Rode:

```powershell
npm run dev
```

O Wrangler sobe o site e as Functions em `http://localhost:8788`.

- `http://localhost:8788/` — Kanban público.
- `http://localhost:8788/admin.html` — painel administrativo.

Para simular o modo demo, deixe `APPS_SCRIPT_URL` vazio e use a senha `admin`.

---

## 6. Segurança

- Cookie de sessão `vf_admin` assinado com **HMAC-SHA256**, `HttpOnly`, `SameSite=Lax`
  e `Secure` em HTTPS.
- CSRF obrigatório (`x-csrf-token`) em toda ação de escrita.
- Rate limit de login: 5 tentativas por IP, com bloqueio de 15 minutos.
- `CF-Connecting-IP` usado para identificar o cliente.
- Cabeçalhos de segurança e CSP definidos em `_headers`.
- `admin.html` com `X-Robots-Tag: noindex`.
- Tokens administrativos nunca chegam ao navegador.

**Observação sobre rate limit:** o contador fica na memória do isolate. A Cloudflare pode
executar mais de um isolate, então o limite é uma proteção adicional, não uma garantia
global. Se precisar de limite distribuído, vincule um namespace KV ou Durable Object e
adapte `admin-api.js`.

---

## 7. Solução de problemas

| Sintoma | Causa provável | Ação |
|---|---|---|
| Kanban mostra `● DEMO` | `APPS_SCRIPT_URL` ausente/errada ou Functions não publicadas | Conferir variáveis e o diretório raiz do projeto. |
| `APPS_SCRIPT_URL não configurada` | Variável não cadastrada no ambiente correto | Cadastrar em Production **e** Preview e refazer o deploy. |
| `Token de leitura obrigatório` | `APPS_SCRIPT_TOKEN` vazio ou diferente de `VF_READ_TOKEN` | Conferir a propriedade no Apps Script e a variável na Cloudflare. |
| `Usuário ou senha inválidos` | `Barramento.gs` ausente/desatualizado no Apps Script | Atualizar o Apps Script e publicar nova versão da Web App. |
| Login do Admin não entra | `ADMIN_PASSWORD` ausente (modo demo usa `admin`) | Cadastrar a senha e refazer o deploy. |
| `This uploader does not yet support projects that require a build process...` | Você está no uploader de assets de Worker/Direct Upload; ele não compila `functions/` | Usar **Git integration** ou `npx wrangler pages deploy .`; não usar `wrangler deploy`. |
| Erro 404 em `/api/*` | `functions/` fora do diretório raiz configurado | Ajustar **Root directory** para esta pasta. |
| Dados velhos após publicar | Cache do navegador | As APIs usam `no-store`; recarregue com Ctrl+F5. |

---

## 8. Checklist de validação

- [ ] `GET /api/visualfil?action=ping` responde JSON do Apps Script.
- [ ] `GET /api/visualfil?action=kanban` retorna cartões (ou erro claro).
- [ ] `index.html` mostra `● ONLINE` e a demanda publicada.
- [ ] `admin.html` autentica com `ADMIN_PASSWORD`.
- [ ] Publicar uma demanda e abrir o Kanban com o token da confecção.
- [ ] Sincronizar o Kanban e conferir os eventos no painel.
- [ ] Auditoria registra as ações de escrita.
