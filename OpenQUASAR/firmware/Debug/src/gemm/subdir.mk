################################################################################
# Automatically-generated file. Do not edit!
################################################################################

# Add inputs and outputs from these tool invocations to the build variables 
C_SRCS += \
../src/gemm/cakv.c \
../src/gemm/cakv_core.c \
../src/gemm/gemm_dispatcher.c \
../src/gemm/gemm_scheduler.c \
../src/gemm/npu_driver.c \
../src/gemm/tep.c 

OBJS += \
./src/gemm/cakv.o \
./src/gemm/cakv_core.o \
./src/gemm/gemm_dispatcher.o \
./src/gemm/gemm_scheduler.o \
./src/gemm/npu_driver.o \
./src/gemm/tep.o 

C_DEPS += \
./src/gemm/cakv.d \
./src/gemm/cakv_core.d \
./src/gemm/gemm_dispatcher.d \
./src/gemm/gemm_scheduler.d \
./src/gemm/npu_driver.d \
./src/gemm/tep.d 


# Each subdirectory must supply rules for building sources it contributes
# [OpenQUASAR 2026-12-15] CaKV scoring kernel: own flags (-O2, NEON allowed, no auto-vectorization).
# A function-level target("fpu=neon") under the project's -O0 spills every NEON register.
src/gemm/cakv_core.o: ../src/gemm/cakv_core.c
	@echo 'Building file (CaKV kernel, -O2 NEON): $<'
	arm-none-eabi-gcc -Wall -O2 -fno-tree-vectorize -g3 -c -fmessage-length=0 -MT"$@" -mcpu=cortex-a9 -mfpu=neon -mfloat-abi=hard -I../../AISSDFTL_bsp/ps7_cortexa9_0/include -MMD -MP -MF"$(@:%.o=%.d)" -MT"$(@)" -o "$@" "$<"
	@echo ' '

src/gemm/%.o: ../src/gemm/%.c
	@echo 'Building file: $<'
	@echo 'Invoking: ARM v7 gcc compiler'
	arm-none-eabi-gcc -Wall -O0 -g3 -c -fmessage-length=0 -MT"$@" -mcpu=cortex-a9 -mfpu=vfpv3 -mfloat-abi=hard -I../../AISSDFTL_bsp/ps7_cortexa9_0/include -MMD -MP -MF"$(@:%.o=%.d)" -MT"$(@)" -o "$@" "$<"
	@echo 'Finished building: $<'
	@echo ' '


