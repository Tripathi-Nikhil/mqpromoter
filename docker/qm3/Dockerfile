FROM mymq:latest
COPY docker/qm3/config.mqsc /etc/mqm/config.mqsc
ENV PATH="/opt/mqm/bin:/opt/mqm/samp/bin:${PATH}"
RUN chown -R mqm:mqm /var/mqm
COPY run.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/run.sh
USER mqm
EXPOSE 1414 9443
VOLUME ["/var/mqm"]
CMD ["run.sh"]