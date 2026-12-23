# CLAUDE.md – MAX Lite

- Läs `SPEC.md` först. Den gäller före denna fil.
- Svara Per på svenska, kort och rakt. Text i appen på svenska. Kod och commits på engelska.
- En etapp i taget enligt SPEC avsnitt 7. Stanna efter varje etapp och vänta på Pers OK.
- Målet är en Jetson Orin Nano 8 GB med JetPack 7. Minnet är trångt: mät innan något läggs till.
- Paketet byggs med `scripts/paketera.ps1`. Jetson ska inte behöva pip, Node eller apt.
- Modellservrar lyssnar bara på 127.0.0.1. Ingen telemetri och inga anrop till internet efter installationen.
- Modellens kod får aldrig köras utanför sandlådan.
