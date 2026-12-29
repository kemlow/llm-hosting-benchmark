"""Read the hardware of the computer that runs the model: this one, or another one over SSH."""

import subprocess

# Prints one "name: value" line for each fact. It only uses tools that a Linux server already has.
# On macOS it only finds the system and the number of processors. Only NVIDIA GPUs are listed.
SCRIPT = r"""
echo "system: $(uname -sr)"
sed -n 's/^model name[[:space:]]*: /processor: /p' /proc/cpuinfo | head -n 1
echo "cpu_count: $(getconf _NPROCESSORS_ONLN)"
sed -n 's/^MemTotal: *\([0-9]*\) kB/memory_kib: \1/p' /proc/meminfo
if command -v nvidia-smi > /dev/null; then
    nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader | sed 's/^/gpu: /'
fi
"""


def parse_hardware(output: str) -> dict:
    """Turn the output of SCRIPT into a record. Facts that are missing stay None."""
    hardware = {
        "system": None,
        "processor": None,
        "cpu_count": None,
        "memory_gib": None,
        "gpus": [],
    }
    for line in output.splitlines():
        name, _, value = line.partition(": ")
        if name == "gpu":
            # If nvidia-smi fails, its message becomes the GPU's name, so a reader will see it.
            parts = zip(("name", "memory", "driver"), value.split(", "), strict=False)
            hardware["gpus"].append(dict(parts))
        elif name == "memory_kib" and value.isdigit():
            hardware["memory_gib"] = round(int(value) / 1024**2, 1)
        elif name == "cpu_count" and value.isdigit():
            hardware["cpu_count"] = int(value)
        elif name in ("system", "processor"):
            hardware[name] = value
    return hardware


def read_hardware(ssh_host: str | None = None) -> dict:
    """Run SCRIPT here, or on `ssh_host`. Raises an error if it cannot run."""
    command = ["sh"]
    if ssh_host:
        # BatchMode: fail at once instead of waiting for someone to type a password.
        command = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", ssh_host, "sh"]
    result = subprocess.run(
        command, input=SCRIPT, capture_output=True, text=True, check=True, timeout=60
    )
    return parse_hardware(result.stdout)
