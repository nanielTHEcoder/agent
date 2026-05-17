**Guide**:

To get an AI model, download a gguf file from hugging face and rename it to "model.gguf" and place it in the same directory as main.py


Requirements:
    1.  Also make sure you have at LEAST 16GB of normal system RAM.
    2.  You also need CUDA version 13.1 for this to work which is an NVIDIA driver that lets software use gpu cores for general purpose computing, it can be downloaded here: https://developer.nvidia.com/cuda-13-1-0-download-archive. (this is for 13.1, im not sure if the newer 13.2 will work. I Have not tested it) Once you have downloaded it you can run "nvcc --version" in the terminal to check if it was installed.
    3.  You must also install all of the pip modules from requirments.txt
    4.  I am using python 3.13.11


Step 2:
   1.  Run the "main.py" script first (recommended in the terminal using "python -m main) and then run the "chat room.pyw" script afterwards to open the gui.

Other things:
    1.  The system prompt is inside "system prompt.txt" which currently only tells the ai that it can search the internet with "/search query=[your search query]".
    
    2.  If you get an error that looks something like this:

    "C:\Users\[USER]\AppData\Local\Temp\pip-install-5sgimzgt\llama-cpp-python_91f23cab852d4790a32bcc70672e78a5\vendor\llama.cpp\ggml\src\ggml-cuda\ggml-cuda.cu:98: CUDA error"

    then that usually means something strange is going on and its usually a one off and will work again if you restart it and wait for it to properly load before sending a prompt.