---
name: chat-loop
description: Validar e, quando o runtime estiver qualificado, executar roteiros de prompts em chats cadastrados com recuperação e continuidade automática.
version: "1.0.0-cl3"
---
# Chat-loop

## Estado e uso atual
CL1 valida localmente TXT e JSON. CL2-A observa a guia selecionada via UIA e cadastra uma conversa existente explicitamente indicada (normal ou dentro de Projeto) em SQLite experimental, sem envio. CL2-B demonstrou criação inicial no Projeto via compositor da rota /project, envio único, ACK observado e cadastro automático experimental. CL3 demonstrou execução sequencial de três prompts TXT de laboratório, com ACK individual e persistência. Ainda não executa roteiros arbitrários. Python 3.10+ padrão, sem dependências externas; observação nativa requer Windows, Edge e Windows PowerShell 5.1 como subprocesso. Para validar:

```powershell
python chat-loop/runtime/validate.py chat-loop/examples/linear.txt
python chat-loop/runtime/validate.py chat-loop/examples/flow.json
python -m unittest discover -s chat-loop/tests -v
```

## Contrato de execução futuro
Entrada: caminho explícito TXT UTF-8 (separador em linha `---PROMPT---`) ou JSON UTF-8 com `version`, `name`, `start`, `chats`, `settings`, `steps`. TXT recebe identidade e destino na inicialização futura. JSON escolhe identidade por `chat`. Em inicialização, selecionar conversa explicitamente indicada ou criar a primeira; cadastrar automaticamente. Depois não adicionar chats existentes arbitrários nem identidades lógicas. Cada linhagem pode crescer: em `atMaxLimit`, criar **e cadastrar automática e obrigatoriamente** novo sucessor, sem cadastro manual; gravar intenção, identidade física, predecessor, geração, motivo, hash do handoff e etapa, verificar transferência e ativar somente depois. Recuperar criação incerta antes de tentar outra. Não usar rotação para contornar cotas de serviço.

Enviar só após identificar destino exato e reservar efeito; confirmar entrega e conclusão da resposta, não apenas clique. Rotear classe de erro via `on` quando houver rotina admissível. `RESUME_ORIGIN` retorna ao ponto de recuperação registrado e reconcilia efeitos antes de repetir. `ROTATE_CHAT` mantém identidade e etapa. `END` encerra roteiro, sem declarar sucesso funcional não verificado. `next` é sequência normal; resultados `on` exigem classificação tipada e verificável pelo runtime. Expandir roteiro só se `allowDynamicSteps` for verdadeiro; novas etapas são propostas validadas append-only, sem ampliar orçamento, destinos ou autoridade. Limites são obrigatórios e finitos; não reenviar efeito incerto, pausar recuperavelmente quando não há caminho admissível. Estado e logs locais fora do checkout. Não executar código arbitrário retornado por chat.

## Testes e evolução
CL1 valida estrutura, destinos, limites, unicidade, codificação, e recusa chaves desconhecidas. Não prova envio, classificação de respostas, rotação, persistência, recuperação ou expansão em runtime. CL2-A comprovou observação de URL de Projeto e cadastro inicial único no Windows; não comprova autenticação de perfil nem entrega. CL2-B provou a criação inicial no laboratório privado; o adaptador publicado foi parametrizado e ainda requer revalidação nativa. CL4–CL8 implementarão e provarão os demais comportamentos. Contrato de referência: https://github.com/alexbonemberger/skill/blob/main/contracts/chat-loop-v1.md . O runtime não depende de acesso ao outro repositório.

## Prova CL2-A
Consultar `runtime/README-CL2A.md` e `evidence/cl2a.json`. O caminho completo do Projeto é parte da identidade; sucessores devem preservar o Projeto. Não publicar URL, prompts ou banco experimental.

## Prova CL2-B
Consultar `runtime/README-CL2B.md` e `evidence/cl2b.json`. A página /project foi observada nativamente; navegação autônoma até ela ainda não foi provada. O ACK UIA não prova término da geração nem atestação de servidor.

## Prova CL3
Consultar `runtime/README-CL3.md` e `evidence/cl3.json`. Três envios consecutivos no mesmo chat, ACKs distintos, estabilidade de interface e persistência SQLite. O worker é preservado; o módulo público não contém bootstrap privado. Não há prova de conclusão universal da resposta nem de rotação.
