# Guia de uso — Kanban de Prioridades (Cloudflare Pages)

Página pública para as confecções e painel administrativo para os analistas.
A demanda exibida é escolhida no painel Admin — as confecções não escolhem, apenas recebem.

> Implementação: `index.html` (pública) + `admin.html` (controle) + `functions/api/`.
> Banco e URL são os mesmos do Visualfil Cloud.

---

## 1. Acessos

| Página | URL | Público |
|---|---|---|
| Kanban | `/` ou `/index.html` | Confecções e analistas |
| Admin | `/admin.html` | Somente analistas/administradores |

No topo do Kanban há os badges:

- `● ONLINE` → lendo do Apps Script (produção).
- `● DEMO` → lendo de `dados_demo.json` (sem backend configurado).
- O badge ao lado mostra a **demanda publicada**.

---

## 2. Para o analista (painel Admin)

### 2.1 Entrar

1. Abra `/admin.html`.
2. Informe a **senha administrativa** (variável `ADMIN_PASSWORD` da Cloudflare; em demo é `admin`).
3. A sessão dura 8 h, com cookie HttpOnly assinado e CSRF. Para sair, use **Sair**.

Se houver 5 tentativas erradas, o IP fica bloqueado por 15 minutos.

### 2.2 Visão geral

Mostra:

- publicação ativa (demanda, modo, confecções, quando foi publicada);
- saúde do barramento (versões, contagem de demandas/agregados/eventos/auditoria);
- botões **🔄 Sincronizar Kanban agora** e **↻ Atualizar painel**.

### 2.3 Publicar uma demanda

1. Aba **📢 Publicação**.
2. Selecione a **Demanda**.
3. Escolha o modo:

| Modo | Efeito |
|---|---|
| `Todas as confecções` | Todos veem a demanda |
| `Somente confecções selecionadas` | Apenas as confecções marcadas na lista |
| `Nenhuma (despublicar)` | Ninguém vê demanda (para entre safras) |

4. Se selecionadas, marque as confecções na lista (Ctrl + clique para múltiplas).
5. Escreva notas opcionais e mantenha **Publicação ativa** marcado.
6. Clique em **📢 Publicar**.

Cada publicação é auditada com ator, ação, alvo e detalhe. Para desativar sem apagar a configuração, use **Despublicar**.

### 2.4 Sincronizar com o Visual Kanban

Na aba **📢 Publicação**, use **🔄 Sincronizar Kanban agora**, ou na Visão geral o botão de mesmo nome.
Isso envia os cartões da demanda publicada ao módulo Kanban (`vk_enviarkanban`), preservando os status já marcados pelas confecções.

> **A sincronização é bidirecional:** além de enviar os pedidos, o botão lê a posição atual de
> cada um no Visual Kanban (`Pendente`/`Em andamento`/`Pronto`/`Entregue`) e grava esses status
> no barramento. Exemplo: se `Pedido 0001` estava `Pendente` no Kanban e `Pronto` no Visual
> Kanban, após sincronizar o Kanban passa a mostrar `Pronto`. O painel informa quantos status
> foram trazidos. Quando a confecção move um pedido pelo app do Kanban, o evento também chega
> automaticamente via `kanban_evento_salvar`.

### 2.5 Tokens de leitura

Aba **🔑 Tokens**:

- cada token fica vinculado a uma ou mais confecções;
- o link **abrir Kanban** já envia `?token=...` e filtra os dados no backend;
- **Gerar / atualizar token** cria um token novo ou atualiza um existente;
- **excluir** revoga o acesso imediatamente (o link para de funcionar).

Entregue o link/token apenas à confecção correspondente.

### 2.6 Demandas, eventos e auditoria

- **📁 Demandas**: lista de demandas ativas (as arquivadas não aparecem no Kanban).
- **📨 Eventos**: mudanças de status vindas do Visual Kanban.
- **🧾 Auditoria**: histórico completo de publicações, tokens e sincronizações.

---

## 3. Para a confecção

1. Abra o link enviado pelo analista (`.../?token=SEU_TOKEN`).
   - Se recebeu só o token, abra a página e cole o token no campo **Token da confecção** → **Entrar**.
2. Confira o badge da demanda publicada. Se aparecer aviso de que a confecção não está autorizada,
   solicite ao analista que inclua sua confecção na publicação.
3. Use os filtros:

| Filtro | Uso |
|---|---|
| Busca | pedido, item, código da confecção, marca |
| Confecção | restringe a uma confecção (quando o token permite várias) |
| Prioridade | Atrasado / Alta / Média / Baixa |
| Status | Pendente / Em andamento / Pronto / Entregue |

4. Abas:

- **🗂️ Quadro**: colunas *A produzir → Em produção → Pronto → Entregue*, com prioridade, saldo, Q.E. e prazo.
- **📄 Planilha**: tabela filtrada, com botão **⤓ Exportar CSV**.

5. Clique em um cartão para ver o detalhe (pedido, item, confecção, código, classificação, última atualização de status).
6. A página atualiza sozinha a cada 2 minutos; use **↻ Atualizar** para forçar.

> O Kanban público é **somente leitura**. Para sinalizar produção, use o **Visual Kanban** com seu usuário de confecção.

---

## 4. Solução de problemas

| Sintoma | Causa provável | Ação |
|---|---|---|
| `Sem demanda publicada no momento` | Nenhuma publicação ativa | Analista publicar no Admin |
| Publicou e os cartões sumiram / caiu no DEMO | Gateway não leu o agregado: token de leitura ausente, `stamp` da demanda desatualizado, ou `modo=selecionadas` sem o token da confecção | Conferir `APPS_SCRIPT_TOKEN`/`VF_ADMIN_TOKEN`, salvar o agregado novamente no Cloud e publicar de novo; liberar a confecção na publicação |
| `Fora da seleção` | Confecção não autorizada | Analista incluir a confecção e publicar novamente |
| Dados desatualizados | Cache/aguardando refresh | Clicar em **↻ Atualizar** |
| `● DEMO` (com aviso `API: ...`) | `APPS_SCRIPT_URL` ausente, ou `APPS_SCRIPT_TOKEN` diferente de `VF_READ_TOKEN`, ou implantação antiga do Apps Script | Conferir as duas variáveis na Cloudflare e a propriedade `VF_READ_TOKEN` no Cloud, publicar nova versão e redeploy |
| Token não funciona | Token revogado ou trocado | Analista gerar novo token |
| `404 /api/v2/user/details` no console | Endpoint interno do Streamlit, não da nossa API | Ignorar |
| `No 'Access-Control-Allow-Origin'` | POST com `Content-Type: application/json` dispara preflight no Apps Script | Não enviar esse header (o app já não envia) |
| Build falha por segredo exposto | Token colocado em arquivo estático em vez de Variable/Secret | Mover para **Variables and Secrets** na Cloudflare e refazer o deploy |
| `Token de leitura obrigatório` | `VF_ADMIN_TOKEN`/`APPS_SCRIPT_TOKEN` vazio ou implantação antiga do Apps Script | Definir `VF_ADMIN_TOKEN` igual ao do Cloud, publicar nova versão e refazer o deploy |
| `Usuário ou senha inválidos` ao publicar/criar token | `Barramento.gs` ausente no projeto ou implantação antiga do Apps Script | Atualizar `Barramento.gs`, publicar nova versão da Web App e redeploy na Cloudflare |

---

## 5. Diagnóstico quando os dados não aparecem

Rode o script abaixo com a URL única e o `VF_ADMIN_TOKEN`; ele percorre a cadeia inteira
e diz exatamente qual etapa falhou:

```powershell
python ..\_shared\testes\diagnostico.py `
  --url 'https://script.google.com/macros/s/SEU_ID/exec' `
  --token 'SEU_VF_ADMIN_TOKEN' `
  --site 'https://seu-projeto.pages.dev'
```

Saída esperada no final: `✓ Tudo OK: demanda ... publicada com N cartões`.
Se aparecer `✗`, a mensagem indica o ajuste necessário (publicar de novo, regravar o agregado,
publicar nova versão do Apps Script ou corrigir variáveis da Cloudflare).

## 6. Rodar localmente

Copie `.dev.vars.example` para `.dev.vars` e preencha antes de rodar:

```powershell
Copy-Item .dev.vars.example .dev.vars
npm run dev
# http://localhost:8788          → Kanban
# http://localhost:8788/admin.html → Admin
python ..\_shared\testes\validar_admin_api.py
```

Em produção, publique esta pasta na Cloudflare Pages com **Git integration** ou `npm run deploy`
(`wrangler pages deploy .`). Não use o uploader de assets nem `wrangler deploy`: as Functions
em `functions/api/` precisam ser publicadas como Pages Functions. Configure as variáveis
descritas em `.dev.vars.example` em **Settings → Variables and Secrets**, tanto em Production
quanto em Preview. A Cloudflare guarda e injeta esses valores nas Functions; `.dev.vars` é
somente para desenvolvimento local. O comando `npm run secrets:push` é uma alternativa
explícita para importar valores do arquivo local, não parte do deploy normal.
