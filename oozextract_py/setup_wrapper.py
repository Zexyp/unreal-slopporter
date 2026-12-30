import os
import re

with open("/usr/src/oozextract/Cargo.toml", "r") as f:
    cargo_toml = f.read()

pkg_match = re.search(r'name\s*=\s*"([^"]+)"', cargo_toml)
crate_name = pkg_match.group(1) if pkg_match else "oozextract"
rust_crate_ident = crate_name.replace("-", "_")

os.makedirs("/usr/src/oozextract_py/src", exist_ok=True)

wrapper_cargo = f"""[package]
name = "oozextract_py"
version = "0.1.0"
edition = "2021"

[lib]
name = "oozextract_py"
crate-type = ["cdylib"]

[dependencies]
pyo3 = {{ version = "0.22", features = ["extension-module"] }}
{crate_name} = {{ path = "../oozextract" }}
"""

with open("/usr/src/oozextract_py/Cargo.toml", "w") as f:
    f.write(wrapper_cargo)

wrapper_lib = f"""use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyBytes;
use {rust_crate_ident}::Extractor;

#[pyfunction]
fn decompress<'py>(
    py: Python<'py>,
    compressed: &[u8],
    uncompressed_size: usize,
) -> PyResult<Bound<'py, PyBytes>> {{
    let mut out = vec![0u8; uncompressed_size];
    let mut extractor = Extractor::new();
    extractor
        .read_from_slice(compressed, &mut out)
        .map_err(|e| PyValueError::new_err(format!("Oodle decompression failed: {{:?}}", e)))?;
    Ok(PyBytes::new_bound(py, &out))
}}

#[pymodule]
fn oozextract_py(m: &Bound<'_, PyModule>) -> PyResult<()> {{
    m.add_function(wrap_pyfunction!(decompress, m)?)?;
    Ok(())
}}
"""

with open("/usr/src/oozextract_py/src/lib.rs", "w") as f:
    f.write(wrapper_lib)
