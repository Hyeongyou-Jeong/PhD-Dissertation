################################################################################
# Automatically-generated file. Do not edit!
################################################################################

# Add inputs and outputs from these tool invocations to the build variables 
C_SRCS += \
../src/gemm/gemm_dispatcher.c \
../src/gemm/gemm_scheduler.c \
../src/gemm/npu_driver.c \
../src/gemm/tep.c 

OBJS += \
./src/gemm/gemm_dispatcher.o \
./src/gemm/gemm_scheduler.o \
./src/gemm/npu_driver.o \
./src/gemm/tep.o 

C_DEPS += \
./src/gemm/gemm_dispatcher.d \
./src/gemm/gemm_scheduler.d \
./src/gemm/npu_driver.d \
./src/gemm/tep.d 


# Each subdirectory must supply rules for building sources it contributes
src/gemm/%.o: ../src/gemm/%.c
	@echo 'Building file: $<'
	@echo 'Invoking: ARM v7 gcc compiler'
	arm-none-eabi-gcc -Wall -O0 -g3 -c -fmessage-length=0 -MT"$@" -mcpu=cortex-a9 -mfpu=vfpv3 -mfloat-abi=hard -I../../AISSDFTL_bsp/ps7_cortexa9_0/include -MMD -MP -MF"$(@:%.o=%.d)" -MT"$(@)" -o "$@" "$<"
	@echo 'Finished building: $<'
	@echo ' '


