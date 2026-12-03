# Ecossistema Visualfil — 3 sistemas amarrados

Uma pasta, três sistemas, um contrato único.

```
ecossistema_visualfil/
├── PLANEJAMENTO.md              ← planejamento único (fases e critérios de aceite)
├── _shared/                     ← contrato canônico (Python + JS), demo e testes
├── visualfil-cloud/             ← Sistema 1: analistas e planejadores (Streamlit)
│   └── appscript/               ← backend Cloud + Barramento.gs (novo)
├── visual-kanban/               ← Sistema 2: analistas e confecções (repo Git próprio)
│   ├── kanban_app.py            ← app Streamlit reconstruído
│   ├── ponte.py                 ← eventos de status -> barramento do Cloud
│   └── static/, android/        ← legado preservado (web estática + APK/OTA)
└── kanban-confeccao-netlify/    ← Sistema 3: visualização por confecção + Admin
    ├── index.html, admin.html
    └── netlify/functions/       ← visualfil-api + admin-api
```

> **Deploy Cloudflare Pages:** a variante `kanban-confeccao-cloudflare/` tem o mesmo
> contrato e as mesmas telas, com Functions nativas (`functions/api/`) e sem dependência
> de Node. Veja o `README.md` dessa pasta para o passo a passo.

## Fluxo de dados (a amarração)

1. O analista sobe XLSX e salva a pré-agregação no **Visualfil Cloud** (`agregado_salvar`).
2. Na página **📢 Publicação** do Cloud, ele escolhe a demanda e as confecções que a veem
   (`publicacao_salvar`) e sincroniza o quadro com o **Visual Kanban** (`sincronizar_kanban`
   → `enviarkanban` no `Code.gs`).
3. O **Kanban Netlify** lê `?action=publicacao` e `?action=kanban` pelo gateway
   `/api/visualfil`; o token por confecção limita os dados exibidos.
4. A confecção movimenta o pedido no **Visual Kanban**; a ponte envia um evento de status
   ao barramento (`kanban_evento_salvar`).
5. O Cloud mescla esses eventos no agregado servido via GET, e o Netlify passa a mostrar
   o status atualizado. Tudo é auditado na aba `AUDITORIA`.

O `codigo_confeccao` e a `chave` do cartão são idênticos nos três sistemas —
`_shared/contrato.py` e `_shared/contrato.js` são testados para produzir o mesmo JSON.

## Executar localmente (modo demo, sem backend)

```powershell
python -m unittest discover -s ecossistema_visualfil\_shared\testes -v

$env:VISUALFIL_DEMO = "1"
python -m streamlit run ecossistema_visualfil\visualfil-cloud\app.py --server.port 8511
python -m streamlit run ecossistema_visualfil\visual-kanban\kanban_app.py --server.port 8512
node ecossistema_visualfil\kanban-confeccao-netlify\dev_server.mjs       # :8513
```

- Cloud: http://localhost:8511 → menu **Publicação**
- Kanban: http://localhost:8512
- Netlify: http://localhost:8513 e Admin: http://localhost:8513/admin.html (senha `admin` em demo)

## Validar

```powershell
python -m unittest discover -s ecossistema_visualfil\_shared\testes -v
python ecossistema_visualfil\_shared\testes\validar_admin_api.py
python ecossistema_visualfil\_shared\sincronizar_contrato.py --check
```

## Produção — os dois Git's

| Repo | Pasta | Remote | Comando |
|---|---|---|---|
| A (raiz) | `Project-autofilter` | `Mativis/Project-autofilters1910` | `git add . ; git commit ; git push` |
| B (aninhado) | `ecossistema_visualfil/visual-kanban` | `Mativis/visual_kanban` | `git -C ecossistema_visualfil/visual-kanban add . ; git -C ... commit ; git -C ... push` |

A pasta `visual-kanban/` está no `.gitignore` do repo A: cada repositório versiona
somente o seu sistema. O deploy em produção usa **uma única URL de Web App** em todos
os lugares (`vfcloud_url`, `kanban_visual_url`, `APPS_SCRIPT_URL`, `VK_URL`) e uma única
planilha, amarrada pelo `VF_ADMIN_TOKEN` e pelo contrato compartilhado.

### Checklist de deploy

**Siga o guia completo: [`DEPLOY_URL_UNICA.md`](DEPLOY_URL_UNICA.md).** Resumo:

1. Use **um único projeto Apps Script** com `VisualfilCloud.gs` + `Barramento.gs` +
   `KanbanUnificado.gs` (gerado). **Nunca** cole `Code.gs` nesse projeto — as funções
   colidem. Use a mesma planilha em `VF_SPREADSHEET_ID` e `VK_SPREADSHEET_ID`.
2. Execute `inicializar()` e `vk_setup()` no editor (umas única vez cada) e publique
   **uma** Web App.
3. Use a mesma URL `/exec` em `vfcloud_url`, `kanban_visual_url`, `APPS_SCRIPT_URL`,
   `VK_URL` e no `apiUrl` do painel estático.
4. Streamlit Cloud: secrets `vfcloud_url`, `vfcloud_usuario`, `vfcloud_senha`,
   `kanban_visual_url`, `kanban_visual_user`, `kanban_visual_senha`, `vf_admin_token`.
5. Netlify: configure `.env.example` (`ADMIN_PASSWORD`, `APPS_SCRIPT_URL`, `VF_ADMIN_TOKEN`).
6. Faça commit/push nos dois repositórios (ordem: B primeiro, depois A).
