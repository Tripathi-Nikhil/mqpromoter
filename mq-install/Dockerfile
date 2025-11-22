FROM rockylinux:8

ENV LICENSE=accept LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8

ARG MQ_TAR_FILE=IBM_MQ_9.x.x_LINUX_X86-64.tar.gz

# Install essentials
RUN dnf -y update && \
    dnf -y install gzip tar findutils which glibc-langpack-en sudo passwd && \
    groupadd -g 2000 mqm || true && \
    useradd -u 2000 -g mqm -s /bin/bash mqm || true && \
    mkdir -p /var/mqm && \
    dnf clean all

# Set password for mqm and root (change/remove for production)
RUN echo "root:nikhil" | chpasswd && echo "mqm:nikhil" | chpasswd && \
    echo 'mqm ALL=(ALL) NOPASSWD:ALL' >> /etc/sudoers

COPY ${MQ_TAR_FILE} /tmp/

RUN cd /tmp && \
    tar -zxvf ${MQ_TAR_FILE} && \
    cd MQServer && \
    ./mqlicense.sh -accept && \
    rpm -ivh MQSeriesRuntime-*.rpm MQSeriesServer-*.rpm MQSeriesClient-*.rpm \
      MQSeriesSDK-*.rpm MQSeriesSamples-*.rpm MQSeriesMan-*.rpm MQSeriesJava-*.rpm \
      MQSeriesJRE-*.rpm MQSeriesGSKit-*.rpm MQSeriesWeb-*.rpm && \
    /opt/mqm/bin/setmqinst -i -p /opt/mqm && \
    cd / && rm -rf /tmp/*

ENV PATH="/opt/mqm/bin:/opt/mqm/samp/bin:${PATH}"

EXPOSE 1414 9443

VOLUME ["/var/mqm"]

CMD ["/bin/bash"]

