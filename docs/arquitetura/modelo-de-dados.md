# Modelo de dados

Campos principais, conforme o código da Sprint 3. `Mensalidade` e `Pagamento` já existiam no `main`.

```mermaid
erDiagram
    USER ||--|| PROFESSOR : "perfil e preferências"
    USER ||--o{ ALUNO : "professor dono"
    USER ||--o{ AULA : "professor dono"
    ALUNO ||--o{ CONTRATO : possui
    CONTRATO ||--o{ CONTRATO_VIGENCIA : "histórico de valores"
    ALUNO ||--o{ AULA : tem
    ALUNO ||--o{ MENSALIDADE : tem
    MENSALIDADE ||--o{ PAGAMENTO : recebe

    PROFESSOR {
        string telefone
        string cidade
        string disciplinas
        decimal valor_hora_padrao "NULL ou > 0"
        int antecedencia_minima_cancelamento_horas "0 a 720"
        int dia_vencimento_padrao "1 a 28"
    }
    CONTRATO {
        string modalidade "AVULSA, MENSALIDADE, PACOTE"
        decimal carga_horaria_semanal
        date data_inicio
        date data_fim "NULL se vigente"
        string situacao "VIGENTE, ENCERRADO"
        string motivo_encerramento
    }
    CONTRATO_VIGENCIA {
        decimal valor "maior que 0"
        date data_inicio
        date data_fim "NULL = aberta"
    }
    AULA {
        datetime data_hora_inicio
        int duracao_minutos
        string status "AGENDADA, REALIZADA, FALTA, CANCELADA"
        string tipo_falta
        bool cobravel "só se CANCELADA"
        datetime data_original "primeira marcação"
        string motivo_remarcacao
        string motivo_cancelamento
    }
    MENSALIDADE {
        date competencia
        decimal valor_total
        date data_vencimento
        string status "PENDENTE, PAGO, VENCIDO"
        text observacoes
    }
    PAGAMENTO {
        decimal valor_pago "maior que 0"
        date data_pagamento
        string forma_pagamento "PIX, DINHEIRO, CARTAO, TRANSFERENCIA, OUTRO"
    }
    ALUNO {
        string situacao "ATIVO, INATIVO"
        decimal saldo_devedor "recalculado pelo financeiro"
    }
```

## Restrições no banco (Sprint 3)
| Tabela | Restrição |
|---|---|
| `Professor` | `professor_valor_hora_nulo_ou_positivo`, `professor_dia_vencimento_1_a_28` |
| `Contrato` | `uniq_contrato_vigente_por_aluno` (parcial), `contrato_carga_horaria_positiva`, `contrato_fim_apos_inicio`, `contrato_situacao_coerente_com_fim` |
| `ContratoVigencia` | `uniq_vigencia_por_inicio`, `uniq_vigencia_aberta_por_contrato` (parcial), `vigencia_valor_positivo`, `vigencia_fim_apos_inicio` |
| `Aula` | `aula_duracao_positiva`, `aula_cobravel_so_se_cancelada` |

> `Mensalidade` (aluno, competência): a unicidade é regra do serviço, não do banco (ADR-16). A view `dashboard_indicadores_financeiros` alimenta o painel e o relatório financeiro.

## Migrations novas
`accounts` 0002–0004 · `contratos` 0001 · `agenda` 0005. Épicos D e E não criaram migrations.
