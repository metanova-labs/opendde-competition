# Reference runtime retrieval

A live public registry manifest lookup resolves the pinned image index to Linux/amd64 manifest `sha256:d96da926c7b8d1a8a0f12fab556d5a583db254de8ea0f3c4c5d1fb0dcfca384e` and the exact tested image configuration `sha256:29ea221fa69de67528ba6822ba6e8b17f32349f53d66495364d86496a1bf41f7`. This checks retrieval metadata, not a second full image download.

The bootstrap now validates every downloaded model asset against the committed size/SHA-256 manifest before declaring setup complete. Its exact verification block passed against all five existing assets on the test host; shell syntax passed. The full download sequence was not repeated. A production GPU/driver/profile still requires the documented isolated acceptance before activation.
