# Farm Guardian reaction classifier

The model uses normalized 512-dimensional image embeddings from OpenAI CLIP ViT-B/32. The baseline uses one linear layer. The optional two-layer MLP uses a 32-unit hidden layer and GELU. Both heads use L2-regularized cross-entropy and share the same frozen CLIP encoder. The input is the image alone.

The collector reads current human reactions on Farm Guardian gem images in channel `1572675202096173146`. It can also filter to a single rater with `--rater`. The classifier interprets ❌ and 👎 as reject, 🤔 and ❓ as unsure, and 👍, ❤️, ✅ and 💯 as approve. Unmapped emojis and conflicting ratings from the same person on an image contribute no vote. Each person contributes at most one vote per unique image. Each image gets equal weight, and the layer learns the fraction of ratings in each class. Images without usable votes remain unlabeled. Class eligibility requires at least two unique images.

The evaluation reserves recent UTC posting dates. Exact duplicate images count once and training images within five difference-hash bits of any holdout image are removed from the evaluation fit. The report compares mean agreement with human votes and log loss with the training majority and class prior. It also reports accuracy against the most-voted class on images with a clear winner. The exported head is then refit on all eligible images.

## Run locally

Run these commands from this directory. The archive includes the pinned CLIP
model and processor configuration files. Download the matching weights and check
their hash before running training or prediction.

```bash
curl -fL 'https://huggingface.co/openai/clip-vit-base-patch32/resolve/bfc19449bc6f18c54292b85378cbccc3ad91a24e/model.safetensors' -o model/model.safetensors
echo '99d28a652e6ec46629ab7047a0ac82c69b1fe11e0ce672c43af65d3a9a3fc05d  model/model.safetensors' | sha256sum -c -
```

The archive is source-only. The collector creates the dataset locally from
current Discord reactions. Use the same collected dataset and holdout date
across runs for a matched comparison. The date below was used in the original
experiment. Choose a newer date if your collection no longer spans it.
The commands use Linux `prlimit` to cap address space.

```bash
python3 collect.py --pages 10 --output data_all
OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 prlimit --as=4294967296:4294967296 python3 classifier.py train --data data_all --output result_all --holdout-from 2026-11-30
OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 prlimit --as=4294967296:4294967296 python3 classifier.py predict /path/to/image.jpg --head result_all/head.npz
```

These commands run the matched comparison and score an image with the exported MLP.

```bash
OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 prlimit --as=4294967296:4294967296 python3 classifier.py train --data data_all --output result_compare --holdout-from 2026-11-30 --compare-mlp
OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 prlimit --as=4294967296:4294967296 python3 classifier.py predict /path/to/image.jpg --head result_compare/mlp_head.npz
```

Both heads use the same normalized final CLIP image projection, reaction labels and temporal split. The comparison reports five MLP initializations. The exported MLP uses seed 0, fixed before evaluation, and is refit on all eligible images.

## Modern Hopfield comparison

```bash
OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 prlimit --as=4294967296:4294967296 python3 classifier.py train --data data_all --output result_hopfield --holdout-from 2026-11-30 --compare-hopfield
OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 prlimit --as=4294967296:4294967296 python3 classifier.py predict /path/to/image.jpg --head result_hopfield/hopfield_leaky_relu_head.npz
```

The comparison reruns both baselines on the same embeddings and split. Each Hopfield head stores the training images' embeddings alongside their vote distributions and reads out a softmax-weighted mixture of those votes. The fixed heads use raw normalized CLIP embeddings and one or three retrieval updates. The learned heads use one update after a shared 16-dimensional linear, two-layer leaky ReLU, or two-block highway projection. The projection is shared by queries and keys. Learned heads use seeds 0–4, leave each training query out of its own retrieval, and use the same L2 coefficient as the baselines. All five variants use inverse temperature 10. The exported heads use seed 0 and are refit on all eligible images. Their files contain image embeddings and vote distributions.

The retrieval uses Eq. 92 of Ramsauer et al., read on 2026-12-01. The choice of linear, leaky ReLU and highway projections also draws on the earlier memory retrieval experiments recorded in provenance (agent:ME seq 1864 and 1870) and the corresponding RLM findings on 2026-11-25. Those prior scores concern text retrieval. [Hopfield Networks Is All You Need](https://openreview.net/pdf?id=tL89RnzIiCd)

Collection reads `DISCORD_BOT_TOKEN` from the environment. Training and prediction run offline. The tested environment used Python 3.14, CPU PyTorch 2.12.0, Transformers 5.14.1, Pillow 12.2.0 and NumPy 2.4.4. `result_all/head.npz` contains the weights, bias, class names and expected encoder revision. `result_all/metrics.json` contains the all-human temporal holdout results.

Sources consulted on 2026-12-01 were the reaction endpoint specification and the pinned model file metadata. The downloaded weights matched the published SHA-256 `99d28a652e6ec46629ab7047a0ac82c69b1fe11e0ce672c43af65d3a9a3fc05d`. [Discord Get Reactions](https://github.com/discord/discord-api-docs/blob/main/developers/resources/message.mdx#get-reactions) · [OpenAI CLIP checkpoint](https://huggingface.co/openai/clip-vit-base-patch32/blob/bfc19449bc6f18c54292b85378cbccc3ad91a24e/model.safetensors)

