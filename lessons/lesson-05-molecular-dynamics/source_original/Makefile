# 用沐曦 MACA 编译器构建（基于 clang，兼容 CUDA 语法）
MXCC ?= /opt/maca/mxgpu_llvm/bin/mxcc
CUBRIDGE ?= /opt/maca/tools/cu-bridge
MACA_HOME ?= /opt/maca

FLAGS = -O3 -std=c++14 -Icommon -Iv1_vanilla -Iv2_neighbor_list -Iv3_tile \
        -I$(CUBRIDGE)/include \
        -L$(CUBRIDGE)/lib -L$(MACA_HOME)/lib \
        -Wl,-rpath,$(CUBRIDGE)/lib -Wl,-rpath,$(MACA_HOME)/lib \
        -lcuda -lruntime_cu
SRC   = main.cu v1_vanilla/nb_v1.cu v2_neighbor_list/nb_v2.cu v3_tile/nb_v3.cu
HDR   = common/system.h common/timer.h v1_vanilla/nb_v1.h \
        v2_neighbor_list/nb_v2.h v3_tile/nb_v3.h

nb_lab: $(SRC) $(HDR)
	$(MXCC) $(FLAGS) -o $@ $(SRC)

clean:
	rm -f nb_lab

.PHONY: clean
