# WayFind showcase deployment

Run from the repo root in Google Cloud Shell with a project account authorized to deploy publicly. The scripts target ac215-508223, us-central1 and a dedicated wayfind-ms5 Autopilot cluster. The existing wayfind-build identity, bucket and Artifact Registry repository are reused. The GKE node identity needs image read access. No Cloud Run settings are changed.

Run each command separately and stop on failure. Builds, storage, GKE and public networking can cost money. Use only approved public course data. This temporary website uses HTTP. Use generic searches and avoid personal information.

1. Run `bash ms5/wayfind.sh check` to inspect project resources.
2. Run `bash ms5/wayfind.sh build` to build the committed app at HEAD. Keep the same commit through deploy.
3. Run `bash ms5/wayfind.sh cluster` to provision the cluster.
4. Run `bash ms5/wayfind.sh deploy` to deploy both images by digest and test a real search. Capture the initial terminal output and verify the website from another device. Keep synthetic samples disabled.
5. Run `bash ms5/wayfind.sh up` and screenshot the command and three ready API replicas.
6. Run `bash ms5/wayfind.sh down` and screenshot the return to one ready replica. This leaves public access running.
7. Use `bash ms5/wayfind.sh verify` to repeat the live test or `bash ms5/wayfind.sh diagnose` to inspect failed pods and events. Review docs/ms5/showcase before committing. Keep screenshots free of private details.
8. Run `python3 ms5/ci.py` on a feature branch. Review the workflow diff. The existing API and Compose jobs run on pull requests. The patch raises the coverage threshold and adds offline tests. Deployment is manual. No cloud credentials are needed for CI.

## After the team retires the demo

Only for the dedicated cluster created here. Check for other workloads with `KUBECONFIG="$HOME/.wayfind-ms5-kubeconfig" kubectl get deployments -A`. Once the team no longer needs the link and you have verified no other workloads depend on the cluster, remove the web Service with `KUBECONFIG="$HOME/.wayfind-ms5-kubeconfig" kubectl -n wayfind delete service web`. Wait for load balancer cleanup. Then run `gcloud container clusters delete wayfind-ms5 --region=us-central1 --project=ac215-508223` and review the confirmation. Check the console for remaining charges, including image and build storage. Keep shared repositories, buckets and service accounts intact.
