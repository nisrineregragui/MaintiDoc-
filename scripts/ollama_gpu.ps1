# Serveur Ollama réservé à MaintiDoc, en Vulkan, sur le port 11435.
# Utile quand le pilote NVIDIA est trop ancien et que CUDA plante. Il partage les modèles déjà
# téléchargés et ne change rien au serveur Ollama habituel (port 11434).
$env:OLLAMA_HOST = '127.0.0.1:11435'
$env:CUDA_VISIBLE_DEVICES = '-1'
$env:OLLAMA_VULKAN = '1'
$env:OLLAMA_NOPRUNE = '1'
ollama serve
