# Gebruik Ubuntu 24.04 als basis
FROM ubuntu:24.04

# Voorkom interactieve vragen tijdens installatie
ENV DEBIAN_FRONTEND=noninteractive

# Installeer de runtime libraries met generieke namen voor Ubuntu 24.04
RUN apt-get update && apt-get install -y --no-install-recommends \
    libopencv-video-dev \
    libopencv-imgproc-dev \
    libopencv-highgui-dev \
    libjxl-dev \
    libcgal-dev \
    libceres-dev \
    libsuitesparse-dev \
    libboost-iostreams-dev \
    libboost-program-options-dev \
    libboost-system-dev \
    libboost-serialization-dev \
    libopenblas-dev \
    liblapack-dev \
    bash \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Stel de library path in binnen de container
ENV LD_LIBRARY_PATH=/usr/lib/x86_64-linux-gnu

# Werkdirectory in de container
WORKDIR /pipeline

# Standaard commando
CMD ["/bin/bash"]
