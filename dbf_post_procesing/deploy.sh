
docker build -t dbf-pipeline .

docker run -it --rm \
-v /prim-dev-p8-dbf-01:/prim-dev-p8-dbf-01 \
dbf-pipeline
