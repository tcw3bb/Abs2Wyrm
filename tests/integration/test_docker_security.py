"""
Integration tests for Docker security configurations.

Tests verify that Docker security enhancements are properly configured:
- .dockerignore excludes sensitive files
- Health check uses curl (lighter than Python)
- Container name is configurable
- Trivy scanning can run (if installed)
"""

import os
import subprocess

import pytest


class TestDockerignoreConfiguration:
    """Test .dockerignore security exclusions."""

    def test_dockerignore_exists(self):
        """Verify .dockerignore file exists."""
        dockerignore_path = os.path.join(
            os.path.dirname(__file__), "../../.dockerignore"
        )
        assert os.path.exists(dockerignore_path), ".dockerignore file not found"

    def test_dockerignore_excludes_env_files(self):
        """Verify .dockerignore excludes environment files."""
        dockerignore_path = os.path.join(
            os.path.dirname(__file__), "../../.dockerignore"
        )
        with open(dockerignore_path) as f:
            content = f.read()

        assert ".env" in content, ".env not excluded in .dockerignore"
        assert ".env.*" in content, ".env.* pattern not excluded"

    def test_dockerignore_excludes_security_files(self):
        """Verify .dockerignore excludes security-sensitive files."""
        dockerignore_path = os.path.join(
            os.path.dirname(__file__), "../../.dockerignore"
        )
        with open(dockerignore_path) as f:
            content = f.read()

        # Check for security-sensitive file patterns
        security_patterns = [
            "*.pem",
            "*.key",
            "*.crt",
            "*.p12",
            "*.pfx",
            "credentials.json",
            "secrets.yaml",
            "cosign.key",
        ]

        for pattern in security_patterns:
            assert (
                pattern in content
            ), f"Security pattern {pattern} not excluded in .dockerignore"

    def test_dockerignore_excludes_cicd_files(self):
        """Verify .dockerignore excludes CI/CD configuration files."""
        dockerignore_path = os.path.join(
            os.path.dirname(__file__), "../../.dockerignore"
        )
        with open(dockerignore_path) as f:
            content = f.read()

        cicd_patterns = [".github/", ".gitea/", ".gitlab-ci.yml", "Jenkinsfile"]

        for pattern in cicd_patterns:
            assert (
                pattern in content
            ), f"CI/CD pattern {pattern} not excluded in .dockerignore"

    def test_dockerignore_excludes_docker_files(self):
        """Verify .dockerignore excludes Docker files."""
        dockerignore_path = os.path.join(
            os.path.dirname(__file__), "../../.dockerignore"
        )
        with open(dockerignore_path) as f:
            content = f.read()

        docker_patterns = ["Dockerfile*", "docker-compose*.yml", ".dockerignore"]

        for pattern in docker_patterns:
            assert (
                pattern in content
            ), f"Docker pattern {pattern} not excluded in .dockerignore"


class TestDockerfileHealthCheck:
    """Test Dockerfile health check configuration."""

    def test_dockerfile_uses_curl_healthcheck(self):
        """Verify Dockerfile uses curl for health checks instead of Python."""
        dockerfile_path = os.path.join(os.path.dirname(__file__), "../../Dockerfile")
        with open(dockerfile_path) as f:
            content = f.read()

        assert "curl" in content, "curl not found in Dockerfile"
        assert (
            "curl -f http://localhost:8000/health" in content
        ), "curl health check not configured correctly"

    def test_dockerfile_installs_curl(self):
        """Verify Dockerfile installs curl package."""
        dockerfile_path = os.path.join(os.path.dirname(__file__), "../../Dockerfile")
        with open(dockerfile_path) as f:
            content = f.read()

        # Check for curl installation (consolidated with other packages in DK-06)
        assert "curl" in content, "curl package not found in Dockerfile"
        assert (
            "apt-get install" in content
        ), "apt-get install command not found in Dockerfile"

    def test_healthcheck_parameters(self):
        """Verify health check has appropriate parameters."""
        dockerfile_path = os.path.join(os.path.dirname(__file__), "../../Dockerfile")
        with open(dockerfile_path) as f:
            content = f.read()

        # Check for health check parameters
        assert "--interval=30s" in content, "Health check interval not set"
        assert "--timeout=3s" in content, "Health check timeout not set to 3s"
        assert "--start-period=5s" in content, "Health check start period not set"
        assert "--retries=3" in content, "Health check retries not set"


class TestDockerComposeConfiguration:
    """Test docker-compose.yml security configuration."""

    def test_compose_uses_configurable_container_name(self):
        """Verify docker-compose.yml uses configurable container name."""
        compose_path = os.path.join(
            os.path.dirname(__file__), "../../docker-compose.yml"
        )
        with open(compose_path) as f:
            content = f.read()

        assert (
            "CONTAINER_NAME" in content
        ), "CONTAINER_NAME variable not found in docker-compose.yml"
        assert (
            "${CONTAINER_NAME:-audiobook-sync}" in content
        ), "CONTAINER_NAME not configured with default value"

    def test_compose_healthcheck_uses_curl(self):
        """Verify docker-compose.yml health check uses curl."""
        compose_path = os.path.join(
            os.path.dirname(__file__), "../../docker-compose.yml"
        )
        with open(compose_path) as f:
            content = f.read()

        assert (
            "curl" in content and "health" in content
        ), "curl-based health check not found in docker-compose.yml"


class TestGitignoreConfiguration:
    """Test .gitignore configuration for security."""

    def test_gitignore_excludes_cosign_keys(self):
        """Verify .gitignore excludes Cosign private keys."""
        gitignore_path = os.path.join(os.path.dirname(__file__), "../../.gitignore")
        with open(gitignore_path) as f:
            content = f.read()

        assert "cosign.key" in content, "cosign.key not excluded in .gitignore"
        assert "*.sig" in content, "*.sig pattern not excluded in .gitignore"


class TestSecurityScripts:
    """Test security scanning and signing scripts."""

    def test_security_scan_script_exists(self):
        """Verify security-scan.sh script exists."""
        script_path = os.path.join(
            os.path.dirname(__file__), "../../scripts/security-scan.sh"
        )
        assert os.path.exists(script_path), "security-scan.sh not found"
        assert os.access(script_path, os.X_OK), "security-scan.sh not executable"

    def test_sign_image_script_exists(self):
        """Verify sign-image.sh script exists."""
        script_path = os.path.join(
            os.path.dirname(__file__), "../../scripts/sign-image.sh"
        )
        assert os.path.exists(script_path), "sign-image.sh not found"
        assert os.access(script_path, os.X_OK), "sign-image.sh not executable"

    def test_verify_image_script_exists(self):
        """Verify verify-image.sh script exists."""
        script_path = os.path.join(
            os.path.dirname(__file__), "../../scripts/verify-image.sh"
        )
        assert os.path.exists(script_path), "verify-image.sh not found"
        assert os.access(script_path, os.X_OK), "verify-image.sh not executable"

    @pytest.mark.skipif(
        subprocess.run(["which", "trivy"], capture_output=True, text=True).returncode
        != 0,
        reason="Trivy not installed",
    )
    def test_trivy_can_scan_image(self):
        """
        Test that Trivy can scan an image (if installed).

        This test is skipped if Trivy is not installed.
        """
        # Just verify trivy command works
        result = subprocess.run(
            ["trivy", "image", "--help"], capture_output=True, text=True
        )
        assert result.returncode == 0, "Trivy image scanning command failed"


class TestCICDConfiguration:
    """Test CI/CD security scanning configuration."""

    def test_gitea_security_workflow_exists(self):
        """Verify Gitea Actions security scanning workflow exists."""
        workflow_path = os.path.join(
            os.path.dirname(__file__), "../../.gitea/workflows/security-scan.yml"
        )
        assert os.path.exists(
            workflow_path
        ), "security-scan.yml workflow not found in .gitea/workflows/"

    def test_security_workflow_has_trivy_scan(self):
        """Verify security workflow includes Trivy scanning."""
        workflow_path = os.path.join(
            os.path.dirname(__file__), "../../.gitea/workflows/security-scan.yml"
        )
        with open(workflow_path) as f:
            content = f.read()

        assert "trivy" in content.lower(), "Trivy scanning not found in workflow"
        # Check for Trivy CLI usage (via Docker image or GitHub Action)
        assert (
            "aquasec/trivy" in content or "aquasecurity/trivy-action" in content
        ), "Trivy not configured in workflow"

    def test_security_workflow_has_dependency_scan(self):
        """Verify security workflow includes dependency scanning."""
        workflow_path = os.path.join(
            os.path.dirname(__file__), "../../.gitea/workflows/security-scan.yml"
        )
        with open(workflow_path) as f:
            content = f.read()

        assert (
            "pip-audit" in content
        ), "pip-audit dependency scanning not found in workflow"


class TestImageSigningDocumentation:
    """Test image signing documentation."""

    def test_image_signing_documentation_exists(self):
        """Verify IMAGE_SIGNING.md documentation exists."""
        doc_path = os.path.join(
            os.path.dirname(__file__), "../../docs/IMAGE_SIGNING.md"
        )
        assert os.path.exists(doc_path), "IMAGE_SIGNING.md not found in docs/"

    def test_documentation_covers_key_topics(self):
        """Verify documentation covers essential topics."""
        doc_path = os.path.join(
            os.path.dirname(__file__), "../../docs/IMAGE_SIGNING.md"
        )
        with open(doc_path) as f:
            content = f.read().lower()

        essential_topics = [
            "cosign",
            "signing",
            "verify",
            "key",
            "security",
            "ci/cd",
        ]

        for topic in essential_topics:
            assert topic in content, f"Documentation missing essential topic: {topic}"
