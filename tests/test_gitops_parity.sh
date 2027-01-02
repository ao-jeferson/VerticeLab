#!/bin/bash
# Teste de paridade HTTP para GET /api/apps/{name}/gitops
# Compara Rust e Python backends

set -e

PYTHON_URL="${PYTHON_BACKEND:-http://localhost:8000}"
RUST_URL="${RUST_BACKEND:-http://localhost:8100}"
APP_NAME="meuapp"

echo "🔍 Teste de paridade GET /api/apps/{name}/gitops"
echo "Python backend: $PYTHON_URL"
echo "Rust backend: $RUST_URL"
echo ""

# Função para testar e comparar respostas
test_endpoint() {
    local nome="$1"

    echo "Testando app: $nome"

    # Rust
    echo "  [Rust] GET /api/apps/$nome/gitops"
    rust_resp=$(curl -s -w "\n%{http_code}" "$RUST_URL/api/apps/$nome/gitops" || echo "error")
    rust_status=$(echo "$rust_resp" | tail -1)
    rust_body=$(echo "$rust_resp" | head -n -1)

    # Python
    echo "  [Python] GET /api/apps/$nome/gitops"
    python_resp=$(curl -s -w "\n%{http_code}" "$PYTHON_URL/api/apps/$nome/gitops" || echo "error")
    python_status=$(echo "$python_resp" | tail -1)
    python_body=$(echo "$python_resp" | head -n -1)

    # Compara status codes
    if [ "$rust_status" = "$python_status" ]; then
        echo "  ✅ Status code match: $rust_status"
    else
        echo "  ❌ Status code mismatch: Rust=$rust_status, Python=$python_status"
        return 1
    fi

    # Se sucesso, valida estrutura JSON
    if [ "$rust_status" = "200" ]; then
        # Verifica campos obrigatórios
        fields=("app" "git" "runtime" "containers" "drift" "timeline" "last_deploy" "backup")
        for field in "${fields[@]}"; do
            if echo "$rust_body" | grep -q "\"$field\""; then
                echo "  ✅ Campo '$field' presente"
            else
                echo "  ❌ Campo '$field' ausente"
                return 1
            fi
        done
    fi

    echo ""
}

# Testa nomes válidos
test_endpoint "$APP_NAME"

# Testa nome inválido (deve retornar 400)
echo "Testando validação de nome (deve ser 400)"
rust_status=$(curl -s -o /dev/null -w "%{http_code}" "$RUST_URL/api/apps/invalid%20name/gitops")
python_status=$(curl -s -o /dev/null -w "%{http_code}" "$PYTHON_URL/api/apps/invalid%20name/gitops")
if [ "$rust_status" = "400" ] && [ "$python_status" = "400" ]; then
    echo "✅ Validação de nome funciona em ambos"
else
    echo "❌ Validação de nome diferente: Rust=$rust_status, Python=$python_status"
fi

echo ""
echo "✅ Teste de paridade concluído"
