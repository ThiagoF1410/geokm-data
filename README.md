# GeoKM — Base rodoviária

Este repositório distribui a base rodoviária offline utilizada pelo aplicativo GeoKM.

## Arquivos

- `malha.json`: manifesto consultado pelo aplicativo.
- `malha_der.gkm`: base compacta pronta para uso offline.
- `gerar_base_der_offline.py`: conversor do KMZ oficial para o formato GeoKM.
- `ATRIBUICAO.md`: fonte, licença e regras de atribuição dos dados.

## Fonte dos dados

Departamento de Estradas de Rodagem do Estado de São Paulo — DER-SP.

Conjunto: [Sistema Rodoviário Estadual](https://dadosabertos.sp.gov.br/dataset/sistema-rodoviario-estadual)

O arquivo convertido preserva código da rodovia, denominação, município, intervalos
quilométricos e geometria necessária para a identificação offline.

## Atualização manual

1. Baixe o KMZ mais recente no portal oficial.
2. Execute:

   ```bash
   python gerar_base_der_offline.py sistema_rodoviario.kmz malha_der.gkm
   ```

3. Calcule o SHA-256 e atualize `malha.json`.
4. Envie os arquivos para a branch `main`.

O aplicativo valida tamanho, SHA-256 e estrutura antes de ativar uma atualização.
