# ACE-Step 1.5 XL turbo

- **For:** music, instrumental or with lyrics, 10 to 600 seconds; takes a tempo and a key.
- **Licence:** MIT (`models/licences/ace-step-1.5-xl-turbo.txt`). Not gated.
- **Parts:** `ACE-Music/acestep-v15-xl-turbo` at `d4a0b288b83ebb7e25a8c0b32c573c22e134e8ee` (20.0 GB) and
  `ACE-Music/Ace-Step1.5` at `19671f406d603126926c1b7e2adc169acbcade22` (10.1 GB: VAE, text encoder, language
  model). Both were published under `ACE-Step/` before.
- **Engine:** its own API server, `ace-step/ACE-Step-1.5` tag `v0.1.8`. The server writes into its checkpoint
  folder, so it gets a folder of links to these weights, never the store itself.
- **Memory:** 14.0 GB at its peak without its language model, on an RTX A6000; the app asks a card for
  16,000 MiB. The publisher states 20 GB. A 30 second track took about 3 seconds once the model was loaded.
- **Trained by us:** no; weights as published.
