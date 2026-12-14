pipeline {
    agent any

    environment {
        DOCKER_IMAGE = "sushanth127/hybrid-cloud-app"
        EC2_HOST     = "13.203.79.226"
        LAMBDA_URL   = "https://2ct4vms4pnl6gyprmnfetibucm0revkg.lambda-url.ap-south-1.on.aws"
    }

    stages {
        stage('1. Checkout Code') {
            steps {
                echo "Pulling latest code from GitHub (Jenkins Build #${env.BUILD_NUMBER})..."
                git branch: 'main', url: 'https://github.com/sushanth-poojary-27/hybrid-cloud-demo.git'
            }
        }

        stage('2. Build Docker Image (Private VM)') {
            steps {
                echo "Building Docker container image on Private Cloud VM..."
                sh "docker build -t ${DOCKER_IMAGE}:latest -t ${DOCKER_IMAGE}:v${env.BUILD_NUMBER} ."
            }
        }

        stage('3. Deploy to Private Cloud (VirtualBox)') {
            steps {
                echo "Deploying container locally on Private Cloud VM (port 8000)..."
                sh """
                    docker rm -f hybrid-private-app || true
                    docker run -d --name hybrid-private-app -p 8000:8000 \
                      -e DEPLOY_ENV="Private Cloud (VirtualBox Kali VM)" \
                      -e BUILD_NUMBER="${env.BUILD_NUMBER}" \
                      -e LAMBDA_URL="${LAMBDA_URL}" \
                      ${DOCKER_IMAGE}:latest
                """
            }
        }

        stage('4. Push Image to Docker Hub') {
            steps {
                echo "Pushing built image to Docker Hub registry..."
                withCredentials([usernamePassword(credentialsId: 'dockerhub-creds', usernameVariable: 'DOCKER_USER', passwordVariable: 'DOCKER_PASS')]) {
                    sh """
                        echo "\$DOCKER_PASS" | docker login -u "\$DOCKER_USER" --password-stdin
                        docker push ${DOCKER_IMAGE}:latest
                        docker push ${DOCKER_IMAGE}:v${env.BUILD_NUMBER}
                    """
                }
            }
        }

        stage('5. Deploy to Public Cloud (AWS EC2 k3s)') {
            steps {
                echo "Deploying to AWS EC2 Kubernetes cluster (${EC2_HOST})..."
                sshagent(credentials: ['aws-ec2-key']) {
                    sh """
                        sed -i 's|BUILD_ID_PLACEHOLDER|${env.BUILD_NUMBER}|g' k8s-deployment.yaml
                        cat k8s-deployment.yaml | ssh -o StrictHostKeyChecking=no -o ServerAliveInterval=15 ubuntu@${EC2_HOST} 'cat > /home/ubuntu/k8s-deployment.yaml && sudo kubectl apply -f /home/ubuntu/k8s-deployment.yaml && sudo kubectl rollout restart deployment/hybrid-cloud-app'
                    """
                }
            }
        }
    }
}