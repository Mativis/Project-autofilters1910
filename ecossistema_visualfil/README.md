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
somente o seu sistema. O deploy em produção é amarrado pelas URLs dos dois Apps Script
(`vfcloud_url` e `kanban_visual_url`) e pelo `VF_ADMIN_TOKEN` configurado no Cloud.

### Checklist de deploy

1. **Apps Script do Cloud:** abra o **projeto que já contém `VisualfilCloud.gs`** e
   **crie um arquivo novo** chamado `Barramento.gs` (não cole sobre o arquivo padrão
   `Código.gs`, nem em um projeto novo). Cole o conteúdo de
   `visualfil-cloud/appscript/Barramento.gs` nesse arquivo. Execute `inicializar()`
   uma vez; configure `VF_ADMIN_TOKEN`, `VK_URL`,
   `VK_USER`, `VK_SENHA`, `VF_READ_TOKEN` e `VF_CONF_TOKENS_JSON`; publique nova versão.
2. **Apps Script do Kanban:** publique `visual_kanban/appscript/Code.gs` como App da Web
   (já existente) e informe a URL em `kanban_visual_url` e em `VK_URL`. **Use a mesma
   planilha do Cloud:** configure `VK_SPREADSHEET_ID` com o mesmo `VF_SPREADSHEET_ID` e
   rode `setup()` no projeto do Kanban — ele cria as abas `VK_*` nessa planilha única
   (nomes prefixados para não colidir com `USUARIOS`/`DEMANDAS`).
3. **Streamlit Cloud:** secrets `vfcloud_url`, `vfcloud_usuario`, `vfcloud_senha`,
   `kanban_visual_url`, `kanban_visual_user`, `kanban_visual_senha`, `vf_admin_token`.
4. **Netlify:** publique `kanban-confeccao-netlify/`; configure as variáveis do
   `.env.example` (principalmente `ADMIN_PASSWORD`, `APPS_SCRIPT_URL`, `VF_ADMIN_TOKEN`).
5. Faça commit/push nos dois repositórios (ordem: B primeiro, depois A).
