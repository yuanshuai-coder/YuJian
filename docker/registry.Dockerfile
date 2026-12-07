FROM scratch
ADD .registry-cache/registry_3.0.0_linux_amd64.tar.gz /distribution/
COPY docker/registry.yml /etc/distribution/config.yml
ENTRYPOINT ["/distribution/registry", "serve", "/etc/distribution/config.yml"]
