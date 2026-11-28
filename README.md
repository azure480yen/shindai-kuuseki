# 寝台・夜行列車 空席ウォッチ
サンライズ出雲・瀬戸とWEST EXPRESS 銀河の空席（○△×）を、GitHub Actions で約2時間ごとに確認して GitHub Pages に出す静的サイト。
- 照会: scripts/*_check.py（e5489 のログインなしの照会結果ページの記号だけを読む。1秒間隔、混雑中は5秒待ち）
- データ: ginga/data.json, sunrise/data.json（Actions の data-bot がコミット）
