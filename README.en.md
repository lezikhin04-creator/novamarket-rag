# NovaMarket

A local Russian-language assistant for support agents. It checks store policies against a synthetic order, separates cash and loyalty points, and shows the source passage for human review. No payment, refund or message is sent.

[Case study](https://lezikhin04-creator.github.io/ai-portfolio/#novamarket) · [Russian guide](README.md) · [Evaluation notes](RESULTS.md)

![Order refund](portfolio/images/refund.png)

## Run locally

Use Python 3.11+ and a writable directory. The first run decompresses and verifies the bundled SQLite snapshot. The default keyword mode works without external packages or a model server.

```sh
python -B -m novamarket_mvp --doctor
python -B -m novamarket_mvp --lexical --open
```

The web server binds to loopback. Keep this demo local and use synthetic data only. A matching bge-m3 model in Ollama enables hybrid retrieval alongside BM25. The bundled dataset contains 1,000 documents and 50,000 orders.

## Verify

```sh
python -B -m unittest discover -s novamarket_mvp/tests -t .
python -B check_demo.py
```

The local keyword run passed 16 unit tests and 36 public examples. The examples were used during development and are not an independent estimate of answer quality.
