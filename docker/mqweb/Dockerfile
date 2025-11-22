# FROM mymq:latest
# COPY docker/mqweb/config.mqsc /etc/mqm/config.mqsc
# COPY docker/mqweb/mqwebuser.xml /var/mqm/web/installations/Installation1/servers/mqweb/mqwebuser.xml
# COPY docker/mqweb/server.xml /var/mqm/web/installations/Installation1/servers/mqweb/server.xml
# ENV PATH="/opt/mqm/bin:/opt/mqm/samp/bin:${PATH}"
# RUN chown -R mqm:mqm /var/mqm
# COPY run.sh /usr/local/bin/
# RUN chmod +x /usr/local/bin/run.sh
# USER mqm
# EXPOSE 1414 9443
# VOLUME ["/var/mqm"]
# CMD ["run.sh"]


FROM mymq:latest
ENV PATH="/opt/mqm/bin:/opt/mqm/samp/bin:${PATH}"
RUN chown -R mqm:mqm /var/mqm
COPY run.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/run.sh
USER mqm
EXPOSE 1414 9443
VOLUME ["/var/mqm"]
CMD ["run.sh"]