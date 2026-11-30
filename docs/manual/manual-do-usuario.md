# Manual do usuário — AulaCerta

> Capturas de tela: **a equipe deve incluir** (marcadas com 📷). Confira os rótulos dos menus num navegador antes de publicar.

## 1. Criar conta
1. Na tela de login, escolha criar conta (`/conta/criar/`).
2. Informe e-mail e senha (a senha não pode ser só numérica). 📷
3. Você entra já logado, com a conta vazia.

## 2. Entrar e sair
- Entre com **e-mail ou nome de usuário** e a senha. Se errar, a mensagem é a mesma para e-mail inexistente e senha incorreta.
- Para sair, use o botão **Sair** no menu lateral.

## 3. Esqueci minha senha
Na tela de login, peça a recuperação, informe o e-mail e siga o link recebido para definir a nova senha. *(Só chega e-mail se o SMTP estiver configurado.)*

## 4. Perfil, senha e preferências
No rodapé do menu lateral: **Meu perfil** (telefone, cidade, disciplinas), **Preferências** e **Alterar senha**.
Preferências: valor-hora padrão (opcional), antecedência mínima de cancelamento (0 a 720 h; padrão 24) e dia de vencimento (1 a 28; padrão 10). 📷

## 5. Cadastrar aluno
*[completar com o fluxo da Sprint 1]*

## 6. Contrato do aluno
Na **ficha do aluno**:
- **Criar contrato:** modalidade (avulsa, mensalidade fixa ou pacote de horas), carga horária semanal, início e valor. Só um contrato vigente por aluno e só para aluno ativo. 📷
- **Visualizar:** dados e histórico de vigências.
- **Renovar:** informe nova data (posterior ao início da vigência atual) e novo valor; a vigência anterior termina no dia anterior.
- **Encerrar:** data e motivo obrigatórios. O sistema lista as aulas agendadas depois da data; elas **não** são canceladas automaticamente.

## 7. Agenda
- **Agendar aula avulsa:** *[completar com a Sprint 2]*
- **Agenda recorrente** (`/agenda/recorrente/`): exige contrato vigente; gera as aulas do período (máx. 366 dias). Conflitos de horário são pulados e listados ("1 aula não foi criada por conflito: 12/11 às 14:00"). Repetir não duplica.
- **Remarcar:** informe a nova data/hora e o motivo. O histórico guarda a primeira data.
- **Cancelar:** informe o motivo. Antes de confirmar, o sistema avisa se o cancelamento ficou **fora do prazo** (aula cobrável).
- **Registrar falta:** escolha obrigatoriamente *justificada* ou *não justificada*.

## 8. Histórico de aulas do aluno
Mostra aulas Realizadas, com Falta e Canceladas, da mais recente para a mais antiga, 10 por página. Filtre por situação e período; os filtros permanecem ao paginar. Para consultar faltas, filtre por "Falta".

## 9. Financeiro
- **Nova mensalidade:** em *Financeiro → Nova mensalidade* (ou na ficha do aluno). Escolha o aluno; o valor do contrato vigente e o
  vencimento das suas preferências já vêm sugeridos. Informe a competência (qualquer dia do mês). Só pode haver uma mensalidade por
  aluno em cada mês ("Já existe mensalidade deste aluno nesta competência"). A mensalidade nasce *Pendente*. 📷
- **Vencida:** a mensalidade pendente cujo vencimento passou aparece como *Vencida* automaticamente.
- **Editar:** valor, vencimento e observações de uma mensalidade em aberto. Paga não pode ser alterada, e o valor não pode ficar
  abaixo do que já foi pago.
- **Registrar pagamento:** botão na lista de mensalidades.
- **Pagamentos** (menu): pagamentos recebidos, com filtro de período e de aluno e o total da seleção. 📷
- **Histórico financeiro** (ficha do aluno): mensalidades e pagamentos em ordem de data, com o saldo em aberto ao final.
- **Situação financeira** (ficha do aluno): *Em dia*, *Pendente* (há valor em aberto, mas nada vencido há mais de 5 dias) ou
  *Inadimplente*, com o total em aberto. 📷
- **Pendências** (menu): o que falta receber, com filtro *Pendente* / *Vencida* e o total a receber.

## 10. Relatórios
No menu *Relatórios* há três abas. Todas têm o botão **Exportar CSV** (abre no Excel, com os mesmos filtros da tela).
- **Alunos:** disciplina, série e contrato vigente; filtro por situação (ativo/inativo). 📷
- **Aulas realizadas:** aulas e horas por aluno no período (padrão: o mês atual) e o total.
- **Financeiro:** faturado, recebido, em aberto e em atraso por mês (padrão: últimos 3 meses; até 36), com gráfico. O botão
  *Por aluno* abre o mesmo mês aberto por aluno. Os valores do mês atual coincidem com os do painel.
