import numpy as np
import pytest

from berlin_lab_pipeline.upscale import srvgg_onnx


def test_srvgg_graph_without_residual_is_nearest_upsampling():
    ort = pytest.importorskip("onnxruntime")
    pytest.importorskip("onnx")
    rng = np.random.default_rng(0)
    w = {
        "body.0.weight": rng.normal(size=(4, 3, 3, 3)).astype(np.float32),
        "body.0.bias": np.zeros(4, np.float32),
        "body.1.weight": np.full(4, 0.1, np.float32),
        # Last conv is zero: the network adds nothing to the upsampled input.
        "body.2.weight": np.zeros((48, 4, 3, 3), np.float32),
        "body.2.bias": np.zeros(48, np.float32),
    }
    sess = ort.InferenceSession(srvgg_onnx(w), providers=["CPUExecutionProvider"])
    x = rng.random((1, 3, 5, 7)).astype(np.float32)
    y = sess.run(None, {"input": x})[0]
    assert y.shape == (1, 3, 20, 28)
    assert np.allclose(y, x.repeat(4, axis=2).repeat(4, axis=3), atol=1e-6)
