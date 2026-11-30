# Matriz de rastreabilidade — Sprint 3

Critério de aceitação (CA) → US → teste unitário. **Caso funcional**: IDs a partir de **CT51**, em `tests/funcionais/test_sprint03.py`.

| US | Descrição | CA | Teste unitário | Nº testes | Caso funcional |
|---|---|---|---|---|---|
| 30313 | Cadastro básico | CA-CONTA-01..03 | `accounts/test_cadastro.py` | 20 | |
| 30314 | Perfil | CA-PERFIL-01 | `accounts/test_perfil.py` | 15 | |
| 30315 | Login | CA-LOGIN-01 | `accounts/test_login.py` | 21 (com 30316) | |
| 30316 | Encerrar sessão | CA-SAIR-01 | `accounts/test_login.py` | — | |
| 30317 | Recuperação de senha | CA-RSENHA-01..03 | `accounts/test_senha.py` | 18 (com 30318) | |
| 30318 | Alterar senha | CA-SENHA-01..02 | `accounts/test_senha.py` | — | |
| 30319/30320 | Preferências | CA-PREF-01, 03 | `accounts/test_preferencias.py` | 20 | |
| 30327 | Criar contrato | CA-CON-01..03 | `contratos/test_criar.py` | 21 | |
| 30329 | Visualizar contrato | CA-CON-04..05 | `contratos/test_detalhe.py` | 10 | |
| 30330 | Renovar contrato | CA-CON-06..07 | `contratos/test_renovar.py` | 14 | |
| 30331 | Encerrar contrato | CA-CON-08..09 | `contratos/test_encerrar.py` | 18 | |
| 30334 | Agenda recorrente | CA-REC-01..03 | `agenda/test_recorrente.py` | 29 | |
| 30335 | Remarcar | ¹ | `agenda/test_remarcar.py` | 22 | |
| 30336 | Cancelar | ¹ | `agenda/test_cancelar.py` | 21 | |
| 30340/30341 | Falta e consulta | ¹ | `agenda/test_falta.py` | 14 | |
| 30342/30343 | Histórico e filtros | CA-HIS-01..03 | `agenda/test_historico.py` | 22 | |
| 30345 | Consultar pagamentos | CA-PAG-03 | `financeiro/test_pagamentos_consulta.py` | 13 | CT56 |
| 30346 | Cadastrar mensalidade | CA-MEN-01, 02, 04 | `financeiro/test_mensalidade_cadastrar.py` | 28 | CT51–CT53 |
| 30347 | Atualizar mensalidade | CA-MEN-02, 03 | `financeiro/test_mensalidade_atualizar.py` | 26 | CT54 |
| 30348 | Histórico financeiro | CA-HFIN-01 | `financeiro/test_historico_financeiro.py` | 12 | CT55 |
| 30349 | Situação financeira | CA-HFIN-02 | `financeiro/test_situacao_financeira.py` | 14 | CT55 |
| 30351 | Pendências | CA-INA-03 | `financeiro/test_pendencias.py` | 15 | CT57 |
| 30352 | Relatório de alunos | CA-RALU-01, 02 | `relatorios/test_relatorio_alunos.py` | 13 | CT59 |
| 30353 | Relatório de aulas | CA-RAUL-01, 02 | `relatorios/test_relatorio_aulas.py` | 16 | CT58 |
| 30354 | Relatório financeiro | CA-RFIN-01, 02, 03 | `relatorios/test_relatorio_financeiro.py` | 27 | CT60 |
| — | Exportação CSV | — | `relatorios/test_csv_export.py` | 3 | — |
| transversal | POST vazio mostra erros | — | `tests/test_post_vazio.py` | 9 | |

¹ Os testes citam a US, mas não o ID do CA; confirme o ID na especificação (OpenProject) ao preencher.

Contagens obtidas pelos `def test_` adicionados no patch; podem diferir dos totais do vault (parametrização, `conftest`).
Os casos funcionais CT51–CT60 (Épicos D e E) estão em `tests/funcionais/test_sprint03.py`; os dos Épicos A–C seguem a mesma numeração quando forem escritos. A coluna "Nº testes" conta funções de teste; os testes parametrizados rodam várias vezes.
