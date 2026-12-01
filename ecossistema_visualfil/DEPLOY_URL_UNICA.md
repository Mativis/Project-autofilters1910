# Deploy com URL única (um projeto Apps Script, um banco)

Todos os três sistemas usam **a mesma Web App** e a **mesma planilha**.

## 1. Projeto Apps Script único

Crie (ou use) um projeto Apps Script com **três arquivos**:

| Arquivo | Origem |
|---|---|
| `VisualfilCloud.gs` | `visualfil-cloud/appscript/VisualfilCloud.gs` |
| `Barramento.gs` | `visualfil-cloud/appscript/Barramento.gs` |
| `KanbanUnificado.gs` | `visualfil-cloud/appscript/KanbanUnificado.gs` (gerado) |

> **Não** coloque `Code.gs` neste projeto — ele tem funções com nomes iguais às do Cloud
> (`_aba`, `_texto`, `_execute`, …). Use sempre o `KanbanUnificado.gs`, cujas funções
> têm prefixo `vk_`. Se `Code.gs` mudar, rode:
> `python _shared/gerar_kanban_unificado.py`.

As ações do Kanban são chamadas com prefixo: `vk_login`, `vk_enviarkanban`,
`vk_listarpedidos`, `vk_atualizarstatus`, `vk_resumo`, `vk_enviarmensagem`, etc.
O `doPost`/`doGet` do Cloud roteia qualquer `action` que comece com `vk_` para o módulo
unificado. Leituras do painel estático devem usar `?payload=<JSON>` com a ação `vk_*`
dentro do JSON — isso já é feito por `static/js/core.js`.

## 2. Propriedades do script (uma vez)

| Propriedade | Valor |
|---|---|
| `VF_SPREADSHEET_ID` | ID da planilha única |
| `VK_SPREADSHEET_ID` | o **mesmo** ID (o módulo unificado o usa) |
| `VF_ADMIN_TOKEN` | segredo server-to-server do barramento |
| `VF_READ_TOKEN` | token de leitura geral |
| `VF_CONF_TOKENS_JSON` | tokens por confecção |
| `VK_URL` | a URL `/exec` desta própria Web App |
| `VK_USER` | usuário **Analista** do Kanban (pode ser `admin`). `VK_SENHA` não é mais necessária: o barramento cria uma sessão interna. |

## 3. Inicializar

No editor do Apps Script, execute uma vez cada função:

1. `inicializar()` → abas do Cloud (`USUARIOS`, `PERMISSOES`, `DEMANDAS`, `AGREGADOS`,
   `PUBLICACOES`, `EVENTOS`, `AUDITORIA`, …).
2. `vk_setup()` → abas do Kanban na **mesma** planilha (`VK_Pedidos`, `VK_Usuarios`,
   `VK_Sessoes`, `VK_Confeccoes`, `VK_Chat`, `VK_Log`, `VK_Config`) e usuário
   `admin` / `admin123`.

## 4. Publicar uma única Web App

**Implantar → Nova implantação → App da Web** (executar como você, acesso: qualquer pessoa).
Copie a URL `/exec` e use-a em **todos** os lugares:

- Streamlit Cloud: `vfcloud_url` **e** `kanban_visual_url`;
- Netlify: `APPS_SCRIPT_URL`;
- Cloud (propriedade `VK_URL`): a mesma URL;
- Painel estático `visual-kanban/static/js/config.js`: `apiUrl` = mesma URL. Se o navegador
  tiver `vk_api_url` salvo pela engrenagem, limpe esse valor no localStorage.

Não há mais URL separada do Visual Kanban.

## 5. Validação

```powershell
python -m unittest discover -s ecossistema_visualfil\_shared\testes -v
```

Os testes conferem os prefixos `vk_`, o roteamento no Cloud e os clients atualizados.
