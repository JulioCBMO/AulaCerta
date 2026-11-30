# Decisões de arquitetura — Sprint 3

Formato: contexto → decisão → consequência.

## Conta
**ADR-01 · Login por e-mail sem trocar o modelo de usuário.**
Contexto: a spec pede login por e-mail; trocar o `User` quebraria contas e migrations existentes.
Decisão: `accounts.backends.EmailOuUsuarioBackend` *estende* o `ModelBackend`: tenta o usuário; se falhar e o texto tiver `@`, busca por e-mail sem diferenciar maiúsculas. E-mail ambíguo (dado legado) é recusado. Contas do cadastro usam `username = e-mail`.
Consequência: nada quebra para contas antigas; permissões seguem funcionando.

**ADR-02 · Resposta idêntica para e-mail inexistente e senha errada** (e na recuperação de senha), para não revelar quem tem conta.

**ADR-03 · `valor_hora_padrao` é `NULL` quando não informado** (antes `0`).
Migrations em **3 etapas** (esquema → dados → constraints) para que linhas legadas (valor 0, dia 31) não derrubem o deploy.

**ADR-04 · Dia de vencimento 1–28** protegido em 3 camadas: formulário, modelo e banco (`CheckConstraint`).

## Contratos
**ADR-05 · O valor mora na vigência** (`ContratoVigencia`), preservando o histórico. A renovação fecha a vigência anterior no dia anterior.

**ADR-06 · Índices únicos parciais no banco:** um contrato vigente por aluno; uma vigência aberta por contrato.

**ADR-07 · Regras em serviços** (`contratos/servicos.py`) com `transaction.atomic()` + `select_for_update()`; o formulário só traduz erros.

**ADR-08 · Encerrar contrato não cancela aulas**; apenas lista as agendadas após a data (fuso local).

## Agenda
**ADR-09 · Falta com tipo obrigatório** (rádio sem padrão), em vez do checkbox em que "não marcar" significava não justificada.

**ADR-10 · Cancelamento:** `cobravel` só pode ser `True` em aula CANCELADA (constraint). Fora do prazo ⇔ `(início − agora) < antecedência`; exatamente na antecedência é dentro. O aviso antes de confirmar usa a mesma função do cancelamento.

**ADR-11 · Remarcação:** `data_original` guarda a **primeira** data; a edição (US 30333) também grava. Se a validação falhar, a aula fica como estava.

**ADR-12 · Recorrência:** cada ocorrência passa pelo mesmo `full_clean` do agendamento avulso, em ponto de salvamento próprio (um conflito não derruba as demais); falha inesperada desfaz tudo; exige contrato vigente; limite de 366 dias; rodar de novo não duplica.

**ADR-13 · Histórico** mostra Realizada, Falta e Cancelada (nunca Agendada), mais recente primeiro, 10 por página; filtros inclusivos no fuso local; paginação preserva filtros.

**ADR-14 · `Professor.do_usuario()` usa `get_or_create`**, para contas antigas sem preferências não quebrarem.

## Financeiro
**ADR-16 · Unicidade (aluno, competência) no serviço, não no banco.**
Contexto: a spec pede recusar a segunda mensalidade do mesmo mês (CA-MEN-02). Os testes do painel
(`dashboard/tests.py`, `test_consistencia.py`) criam de propósito várias mensalidades do mesmo aluno e
competência, para provar que o JOIN da view `dashboard_indicadores_financeiros` não duplica valores; e uma
constraint nova recriaria a tabela no SQLite, onde essa view depende dela.
Decisão: `financeiro.servicos.criar_mensalidade` normaliza a competência para o dia 1 e recusa duplicata dentro de
uma transação com `select_for_update()` no aluno. Consequência: o Admin ainda consegue criar duplicata; migrar para
constraint exige antes ajustar esses testes e recriar a view na migration.

**ADR-17 · `Aluno.saldo_devedor` é recalculado, não incrementado.** Criar ou editar mensalidade chama
`recalcular_saldo_devedor`: soma do saldo das mensalidades não pagas. É idempotente e não deriva. `Pagamento.registrar`
segue debitando como antes.

**ADR-18 · Mensalidade vencida é marcada sob demanda.** PENDENTE com vencimento anterior a hoje vira VENCIDO ao abrir a
lista, a ficha, o histórico ou as pendências (`marcar_vencidas`) e pelo comando `marcar_vencidas`. O dia do vencimento
ainda não é atraso; a *inadimplência* continua valendo só após 5 dias (a ficha usa a mesma regra da tela de inadimplentes).
O painel e a API de estatísticas **não** marcam, para não alterar os números que já têm testes.

**ADR-19 · Edição de mensalidade:** paga não edita; o valor não cai abaixo do já pago; valor igual ao pago quita; o status
acompanha o novo vencimento (futuro tira de VENCIDO, passado coloca).

## Relatórios
**ADR-20 · O relatório financeiro reaproveita a view de indicadores** para faturado, recebido e em aberto — assim o mês
atual bate com o painel (CA-RFIN-03, coberto por teste). "Em atraso" (saldo das não pagas com vencimento já passado) não
existe na view e é calculado à parte. Meses sem movimento aparecem zerados; máximo de 36 meses.

**ADR-21 · CSV** com `;`, UTF-8 com BOM e vírgula decimal (abre direto no Excel em português). Texto começando com `=`, `+`,
`-` ou `@` recebe apóstrofo (injeção de fórmula); números não sofrem isso.

## Transversal
**ADR-15 · `config.http.dados_do_post(request)`** substitui `request.POST or None`: um POST vazio é um formulário *ligado* e deve mostrar erros.
