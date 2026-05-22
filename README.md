# Agent
## An ai agent built in python

## Links

readme links:

> [Installation Guide](./README.md#installation-guide)

> [Requirements](./README.md#requirements)

> [Other Notes](./README.md#other-notes)

> [Known Errors](./README.md#known-errors)

web links:

> [huggingface.co](https://huggingface.co/models?pipeline_tag=text-generation&num_parameters=min:0,max:24B&library=gguf&apps=llama.cpp&sort=trending)

> [developer.nvidia.com](https://developer.nvidia.com/cuda-13-1-0-download-archive)


### Installation Guide

Step 1
- download gguf file from [hugging face here](https://huggingface.co/models?pipeline_tag=text-generation&num_parameters=min:0,max:24B&library=gguf&apps=llama.cpp&sort=trending)
- rename it to "model.gguf"
- place it in the same directory as [main.py](./main.py)

Step 2
- download CUDA from [NVIDIA's website here](https://developer.nvidia.com/cuda-13-1-0-download-archive)
- Once you have downloaded it run "nvcc --version" in the terminal to check if it was installed
- install all of the pip modules from requirments.txt
    > Ive only tested Python version 3.13.11

Step 3
- Run the [main.py](./main.py) script first and then run the [chat-room.pyw](chat-room.pyw) script afterwards to open the gui.
    > i recommended in the terminal using ```python -m main```

---
### Requirements

- (Very highly recommended) at least 16GB of normal system RAM
- You also need CUDA version 13.1 for this to work which is an NVIDIA driver that lets software use gpu cores for general purpose computing
    > this is for 13.1, im not sure if the newer 13.2 will work. I Have not tested it

---
### Other notes
The system prompt is inside [system-prompts](./system-prompt.txt) which currently only tells the ai that it can search the internet with 
```
/search query=[your search query]
```

---
### Known possible errors

```
C:\Users\[USER]\AppData\Local\Temp\pip-install-5sgimzgt\llama-cpp-python_91f23cab852d4790a32bcc70672e78a5\vendor\llama.cpp\ggml\src\ggml-cuda\ggml-cuda.cu:98: CUDA error
```

Usually means something strange is going on and its usually a one off and will work again if you restart it and wait for it to properly load before sending a prompt.
