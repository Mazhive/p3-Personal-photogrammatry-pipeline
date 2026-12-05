# Gebaseerd op de labels in de historie
FROM ubuntu:24.04

# Standaard omgevingsvariabelen uit de config
ENV PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

# De commando's die de tweede laag vormen (OpenMVS dependencies)
RUN /bin/sh -c apt-get update && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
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
    libboost-python-dev && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

# Standaard opstartcommando
CMD ["/bin/bash"]